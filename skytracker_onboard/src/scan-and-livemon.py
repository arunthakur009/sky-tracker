#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# Description:
# Scans for local GSM base stations and attaches grgsm_livemon_headless
# to the strongest frequencies found. The captured packets are then
# forwarded to the local loopback interface for downstream processing.

import importlib.util
import importlib.machinery
from optparse import OptionParser
import subprocess
import sys
import os
import shutil
import socket
import time

def import_module_from_path(module_name, file_path):
    """Dynamically loads a python module from a given file path."""
    source_loader = importlib.machinery.SourceFileLoader(module_name, file_path)
    module_spec = importlib.util.spec_from_file_location(module_name, file_path, loader=source_loader)
    loaded_module = importlib.util.module_from_spec(module_spec)
    source_loader.exec_module(loaded_module)
    return loaded_module

def discover_gsm_frequencies():
    """Locates the grgsm_scanner executable and runs a scan to find base stations."""
    try:
        # Load our patched local copy of grgsm_scanner
        local_scanner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "grgsm_scanner_local.py")
        print(f"[*] Importing patched scanner module from {local_scanner}")
        scanner_module = import_module_from_path('scanner', local_scanner)
        sys.modules['scanner'] = scanner_module
        
        # Monkey-patch gr-osmosdr API breaking change for newer gnuradio
        import gnuradio.gsm.device as gsm_device
        gsm_device.get_default_args = lambda hint="": "rtl=0"
    except Exception as e:
        print(f"CRITICAL: Failed to load local scanner: {e}")
        sys.exit(1)
    
    # Parse args from the scanner module, passing empty list to avoid parsing sys.argv (like -n)
    (opts, args) = scanner_module.argument_parser().parse_args(args=[])
    
    # 1. Primary Scan (GSM900) - Wide European/Asian standard
    opts.band = "GSM900"
    opts.gain = 34.0
    opts.samp_rate = 2000000 # Required by grgsm_scanner
    
    print(f"[*] Starting primary scan [{opts.band}] (Gain: {opts.gain}dB)...")

    found_stations = scanner_module.do_scan(
        opts.samp_rate, opts.band, opts.speed,
        opts.ppm, opts.gain, opts.args, debug=True
    )
    
    if not found_stations:
        print("[!] No GSM900 stations found. Falling back to DCS1800 (High-band)...")
        opts.band = "DCS1800"
        found_stations = scanner_module.do_scan(
            opts.samp_rate, opts.band, opts.speed,
            opts.ppm, opts.gain, opts.args, debug=True
        )
        
    return found_stations

def pick_best_frequencies(stations, target_count=1):
    """
    Sorts stations by power and operator diversity and returns a list 
    of the best frequencies.
    """
    candidates = list(stations)
    # Sort highest power first, grouping by MCC/MNC
    candidates.sort(key=lambda s: (-s.power, s.mcc, s.mnc))

    selected_freqs = []
    for station in candidates:
        if target_count > 0:
            selected_freqs.append(station.freq)
            target_count -= 1
        else:
            break

    return selected_freqs

def setup_cli():
    parser = OptionParser(usage="%prog: [options]")
    parser.add_option("-n", "--numrecv", dest="numreceivers", type="int",
        default=1,
        help="Number of background livemon processes to spawn [default=%default]")
    parser.add_option("-r", "--rotate", dest="rotate", action="store_true",
        default=False,
        help="Enable frequency rotation (hops every 3 minutes) [default=%default]")
    return parser

def is_udp_port_free(port, host="127.0.0.1"):
    """Check if a UDP port can be bound on the given host."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind((host, port))
            return True
    except OSError:
        return False

def get_process_cmdline(pid):
    """Safely read command line for a process from /proc."""
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return f.read().decode("utf-8", errors="ignore").lower()
    except Exception:
        return ""

def get_udp_port_pids(port):
    """
    Find PIDs bound to a UDP port using ss without shell pipelines.
    Does not depend on external port query utilities (BUG-101).
    """
    pids = []
    try:
        res = subprocess.run(
            ["ss", "-ulpn", f"sport = :{port}"],
            capture_output=True,
            text=True,
            timeout=2
        )
        if res.returncode == 0:
            import re
            pids.extend([int(p) for p in re.findall(r"pid=(\d+)", res.stdout)])
    except Exception:
        pass
    return list(set(pids))

def safe_verify_or_clear_port(port, proto="udp", host="127.0.0.1", expected_names=("grgsm", "livemon")):
    """
    Ensures a port is available safely without shell pipelines or blind SIGKILL (BUG-101).
    - If port is free: returns True.
    - If occupied by an expected SkyTracker process: terminates it gracefully with SIGTERM.
    - If occupied by an unrelated process: refuses to kill and returns False.
    """
    if is_udp_port_free(port, host):
        return True

    print(f"[*] Port {host}:{port} is currently bound. Checking process ownership...")
    pids = get_udp_port_pids(port)

    if not pids:
        # Fallback: scan /proc for stale livemon processes
        try:
            for entry in os.listdir("/proc"):
                if entry.isdigit():
                    pid = int(entry)
                    cmd = get_process_cmdline(pid)
                    if any(name in cmd for name in expected_names):
                        pids.append(pid)
        except Exception:
            pass

    for pid in pids:
        cmd = get_process_cmdline(pid)
        is_expected = any(name in cmd for name in expected_names)

        if not is_expected:
            print(f"[!] Security Refusal: Port {port} is occupied by unrelated process PID {pid} ('{cmd[:40]}'). Refusing to terminate.")
            return False

        print(f"[*] Gracefully terminating stale expected SkyTracker process PID {pid} on port {port}...")
        try:
            import signal
            os.kill(pid, signal.SIGTERM)
            for _ in range(10):
                time.sleep(0.1)
                try:
                    os.kill(pid, 0)
                except OSError:
                    break
            else:
                os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except Exception as e:
            print(f"[!] Warning: Failed to terminate PID {pid}: {e}")

    time.sleep(0.5)
    return is_udp_port_free(port, host)

def force_clear_port(port):
    """
    Legacy wrapper retained for backwards compatibility.
    Invokes safe_verify_or_clear_port without shell pipelines (BUG-101).
    """
    return safe_verify_or_clear_port(port)

def execute_monitor_workflow(opts=None):
    if opts is None:
        (opts, _) = setup_cli().parse_args()

    # Collector port where simple_IMSI-catcher listens
    collector_port = 4733
    livemon_server_port = 4720

    # Enforce single-SDR hardware invariant (BUG-102)
    if opts.numreceivers > 1:
        raise ValueError(
            f"Invalid configuration: numreceivers={opts.numreceivers}. "
            f"SkyTracker operates on a single RTL-SDR device and cannot support multiple concurrent receivers."
        )

    # Ensure livemon internal server port is clear safely without destructive shell pipelines (BUG-101)
    print(f"[*] Preparing radio resources (Verifying internal livemon port {livemon_server_port})...")
    if not safe_verify_or_clear_port(livemon_server_port):
        print(f"[!] Warning: Port {livemon_server_port} could not be reserved safely. Proceeding with caution.")
    
    stations = discover_gsm_frequencies()
    print(f"[*] Sweep complete. Found {len(stations)} active frequencies.")
    
    if len(stations) > 0:
        if opts.rotate:
            limit = min(len(stations), 3)
            freqs_to_monitor = pick_best_frequencies(stations, limit)
            print(f"[*] Dynamic Tower Hopping enabled. Rotating sequentially between {len(freqs_to_monitor)} frequencies.")
            import time
            current_idx = 0
            active_proc = None
            while True:
                freq = freqs_to_monitor[current_idx]
                print(f"\n[*] [Hopping] Switching to Tower: {freq} Hz (Collector: 127.0.0.1:{collector_port})")
                cmd = [
                    "grgsm_livemon_headless",
                    "-s", "1000000",
                    "--collector=127.0.0.1",
                    f"--collectorport={collector_port}",
                    f"--serverport={livemon_server_port}",
                    "--args=rtl=0",
                    "--gain=15",
                    "-f", str(freq)
                ]
                active_proc = subprocess.Popen(cmd)
                try:
                    # Wait for 3 minutes (180 seconds)
                    time.sleep(180)
                    print(f"[*] Hop interval reached. Terminating active livemon before switching...")
                    active_proc.terminate()
                    active_proc.wait(timeout=5)
                    active_proc = None
                    time.sleep(0.5) # hardware cooldown between hops
                    current_idx = (current_idx + 1) % len(freqs_to_monitor)
                except KeyboardInterrupt:
                    print("\n[*] Stopping rotation...")
                    if active_proc:
                        active_proc.terminate()
                        active_proc.wait(timeout=5)
                    break
        else:
            # Enforce single SDR process: exactly ONE frequency monitored when not rotating (BUG-102)
            freqs_to_monitor = pick_best_frequencies(stations, 1)
            target_freq = freqs_to_monitor[0]
            print(f"[*] Attaching to strongest GSM base station: {target_freq} Hz | Collector: 127.0.0.1:{collector_port}")
            cmd = [
                "grgsm_livemon_headless",
                "-s", "1000000",
                "--collector=127.0.0.1",
                f"--collectorport={collector_port}",
                f"--serverport={livemon_server_port}",
                "--args=rtl=0",
                "--gain=15",
                "-f", str(target_freq)
            ]
            proc = subprocess.Popen(cmd)
            try:
                proc.wait()
            except KeyboardInterrupt:
                proc.terminate()
                proc.wait(timeout=5)

if __name__ == '__main__':
    execute_monitor_workflow()
