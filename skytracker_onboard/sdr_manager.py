"""
sdr_manager.py
--------------
Centralized single-SDR hardware resource manager and lifecycle state machine.
Enforces mutual exclusion across all SDR-consuming tasks (spectrum sweeping,
GSM scanning, and live monitoring), ensuring only ONE process owns the RTL-SDR
dongle at any time.
"""

import os
import sys
import time
import signal
import asyncio
import logging
import subprocess
from enum import Enum
from typing import Dict, Optional, Any

logger = logging.getLogger("sdr_manager")

class SDRMode(str, Enum):
    IDLE = "IDLE"
    SPECTRUM_SWEEPING = "SPECTRUM_SWEEPING"
    GSM_SCANNING = "GSM_SCANNING"
    GSM_LIVEMON = "GSM_LIVEMON"
    IMSI_PIPELINE = "IMSI_PIPELINE"
    STOPPING = "STOPPING"


class SDRManager:
    """
    Manages process lifecycles and hardware allocation for a single RTL-SDR device.
    """
    def __init__(self, base_dir: Optional[str] = None):
        self.base_dir = base_dir or os.path.dirname(os.path.abspath(__file__))
        self.src_dir = os.path.join(self.base_dir, "src")
        self.log_dir = os.path.join(self.base_dir, "logs")
        os.makedirs(self.log_dir, exist_ok=True)

        self.current_mode: SDRMode = SDRMode.IDLE
        self.processes: Dict[str, Optional[subprocess.Popen]] = {
            "scan_livemon": None,
            "imsi_catcher": None,
            "gsm_node": None,
        }
        self._open_log_handles = []
        self._lock = asyncio.Lock()
        self.python_bin = sys.executable

    def _get_log_handle(self, name: str):
        """Open a dedicated line-buffered log file for each sub-process."""
        log_path = os.path.join(self.log_dir, f"{name}.log")
        fh = open(log_path, "a", buffering=1)
        self._open_log_handles.append(fh)
        return fh

    def get_status(self) -> Dict[str, Any]:
        """Returns the current state machine mode and process status."""
        proc_status = {}
        for name, proc in self.processes.items():
            if proc is not None:
                is_running = proc.poll() is None
                proc_status[name] = "running" if is_running else "stopped"
            else:
                proc_status[name] = "stopped"

        # If all SDR processes stopped, ensure mode is IDLE (unless actively stopping)
        if self.current_mode != SDRMode.STOPPING and not any(s == "running" for s in proc_status.values()):
            self.current_mode = SDRMode.IDLE

        return {
            "mode": self.current_mode.value,
            "sdr_locked": self.current_mode != SDRMode.IDLE,
            "processes": proc_status,
        }

    async def _stop_all_unlocked(self) -> None:
        """
        Internal worker: terminates all active processes and resets hardware.
        MUST be called while self._lock is already held.
        """
        self.current_mode = SDRMode.STOPPING
        logger.info("Stopping all SDR tracking processes...")

        # 1. Graceful SIGTERM to process groups
        for name, proc in self.processes.items():
            if proc is not None and proc.poll() is None:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                except Exception as e:
                    logger.warning(f"Error terminating process group {name}: {e}")
                    try:
                        proc.terminate()
                    except Exception:
                        pass

        # 2. Wait up to 3 seconds for clean exit
        for _ in range(6):
            if all(p is None or p.poll() is not None for p in self.processes.values()):
                break
            await asyncio.sleep(0.5)

        # 3. Forceful SIGKILL for any stubborn processes
        for name, proc in self.processes.items():
            if proc is not None and proc.poll() is None:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except Exception:
                    pass
            self.processes[name] = None

        # 4. Run nuclear reset script to clear any orphaned background tools
        reset_script = os.path.join(self.base_dir, "reset_sdr.sh")
        if os.path.exists(reset_script):
            subprocess.run(["bash", reset_script], capture_output=True)

        await asyncio.sleep(1.0) # Hardware settling cooldown
        self.current_mode = SDRMode.IDLE
        logger.info("All SDR processes stopped. State is IDLE.")

    async def stop_all(self) -> None:
        """
        Gracefully terminates all active SDR and sniffing processes,
        clearing the hardware lock and restoring the dongle.
        """
        async with self._lock:
            await self._stop_all_unlocked()

    async def start_spectrum_node(self) -> Dict[str, Any]:
        """
        Transitions to SPECTRUM_SWEEPING mode (gsm_node.py).
        Safely stops any running GSM scanning to prevent SDR contention.
        Atomically executes preemption and startup under self._lock (BUG-103).
        """
        async with self._lock:
            if self.current_mode != SDRMode.IDLE:
                logger.info(f"Preempting current mode {self.current_mode.value} for SPECTRUM_SWEEPING")
                await self._stop_all_unlocked()

            self.current_mode = SDRMode.SPECTRUM_SWEEPING
            node_script = os.path.join(self.src_dir, "gsm_node.py")
            log_fh = self._get_log_handle("gsm_node")

            logger.info(f"Launching GSM Node: {node_script}")
            self.processes["gsm_node"] = subprocess.Popen(
                [self.python_bin, "-u", node_script],
                start_new_session=True,
                stdout=log_fh,
                stderr=log_fh,
            )

            # Health verification
            await asyncio.sleep(1.0)
            if self.processes["gsm_node"].poll() is not None:
                self.current_mode = SDRMode.IDLE
                raise RuntimeError("GSM Node process died immediately upon launch.")

            return {"message": "GSM Node started (Spectrum sweeping active)", "mode": self.current_mode.value}

    async def start_imsi_pipeline(self, db_path: str, rotate: bool = True) -> Dict[str, Any]:
        """
        Transitions to IMSI_PIPELINE mode (scan-and-livemon.py + simple_IMSI-catcher.py).
        Safely stops any running spectrum node before claiming the SDR.
        Atomically executes preemption and startup under self._lock (BUG-103).
        """
        async with self._lock:
            if self.current_mode != SDRMode.IDLE:
                logger.info(f"Preempting current mode {self.current_mode.value} for IMSI_PIPELINE")
                await self._stop_all_unlocked()

            self.current_mode = SDRMode.IMSI_PIPELINE
            scan_script = os.path.join(self.src_dir, "scan-and-livemon.py")
            catcher_script = os.path.join(self.src_dir, "simple_IMSI-catcher.py")


            # 1. Start IMSI sniffer/catcher first so the UDP port is ready
            catcher_log = self._get_log_handle("imsi_catcher")
            logger.info(f"Launching IMSI Catcher: {catcher_script}")
            catcher_cmd = [self.python_bin, "-u", catcher_script, "-a", "-w", db_path, "-p", "4733"]
            self.processes["imsi_catcher"] = subprocess.Popen(
                catcher_cmd,
                start_new_session=True,
                stdout=catcher_log,
                stderr=catcher_log,
            )

            await asyncio.sleep(0.5)
            if self.processes["imsi_catcher"].poll() is not None:
                self.current_mode = SDRMode.IDLE
                raise RuntimeError("IMSI Catcher failed to start. Port may be occupied.")

            # 2. Start scan-and-livemon
            scan_log = self._get_log_handle("scan_livemon")
            scan_cmd = [self.python_bin, "-u", scan_script]
            if rotate:
                scan_cmd.append("-r")

            logger.info(f"Launching GSM Scanner & Livemon: {scan_script}")
            self.processes["scan_livemon"] = subprocess.Popen(
                scan_cmd,
                start_new_session=True,
                stdout=scan_log,
                stderr=scan_log,
            )

            await asyncio.sleep(1.0)
            if self.processes["scan_livemon"].poll() is not None:
                # Terminate catcher if scanner failed
                if self.processes["imsi_catcher"] and self.processes["imsi_catcher"].poll() is None:
                    self.processes["imsi_catcher"].terminate()
                self.current_mode = SDRMode.IDLE
                raise RuntimeError("GSM Scanner died immediately upon launch.")

            return {
                "message": "SkyTracker IMSI Pipeline started (Scanner & Catcher active)",
                "mode": self.current_mode.value
            }
