"""
tests/test_bug_hardening.py
---------------------------
Regression tests for second-pass hardening defects:
- BUG-101: Safe, ownership-aware port verification without shell pipelines or blind SIGKILL
- BUG-102: Strict mechanical enforcement of single-SDR invariant in scan-and-livemon
- BUG-103: Atomic mode preemption in SDRManager eliminating concurrency race conditions
- BUG-104: Immediate assignment catcher default target port 4733
- DOC-003: Initial telemetry_data metrics schema completeness
"""

import os
import sys
import time
import socket
import signal
import asyncio
import subprocess
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Ensure skytracker_onboard and src are in path
BASE_DIR = Path(__file__).resolve().parent.parent
ONBOARD_DIR = BASE_DIR / "skytracker_onboard"
SRC_DIR = ONBOARD_DIR / "src"

sys.path.insert(0, str(ONBOARD_DIR))
sys.path.insert(0, str(SRC_DIR))

import sdr_manager
from sdr_manager import SDRManager, SDRMode


# Dynamically load scan-and-livemon.py
import importlib.util
scan_script_path = str(SRC_DIR / "scan-and-livemon.py")
spec = importlib.util.spec_from_file_location("scan_and_livemon", scan_script_path)
scan_and_livemon = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scan_and_livemon)


# ==============================================================================
# BUG-101 TESTS: Port Verification & Safe Cleanup
# ==============================================================================

def test_bug101_port_cleanup_free_port():
    """
    Test 1: When port is free, safe_verify_or_clear_port returns True
    without attempting any process termination.
    """
    # Pick an ephemeral port that is free
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        free_port = s.getsockname()[1]

    # Port is now closed and free
    assert scan_and_livemon.is_udp_port_free(free_port) is True
    res = scan_and_livemon.safe_verify_or_clear_port(free_port)
    assert res is True


def test_bug101_port_cleanup_occupied_by_expected_process(monkeypatch):
    """
    Test 2: When port is occupied by an expected SkyTracker process (e.g. grgsm_livemon),
    it is gracefully terminated and the port is cleared.
    """
    mock_pid = 99991
    killed_signals = []

    # Mock port being initially bound, then becoming free
    state = {"bound": True}
    def mock_is_free(port, host="127.0.0.1"):
        return not state["bound"]

    monkeypatch.setattr(scan_and_livemon, "is_udp_port_free", mock_is_free)
    monkeypatch.setattr(scan_and_livemon, "get_udp_port_pids", lambda port: [mock_pid])
    monkeypatch.setattr(scan_and_livemon, "get_process_cmdline", lambda pid: "/usr/bin/python3 grgsm_livemon_headless -f 935000000")

    def mock_kill(pid, sig):
        killed_signals.append((pid, sig))
        state["bound"] = False

    monkeypatch.setattr(os, "kill", mock_kill)

    res = scan_and_livemon.safe_verify_or_clear_port(4720)
    assert res is True
    assert (mock_pid, signal.SIGTERM) in killed_signals


def test_bug101_port_cleanup_occupied_by_unrelated_process(monkeypatch):
    """
    Test 3: When port is occupied by an UNRELATED process (e.g. system service),
    it REFUSES to kill it, sends no signals, and returns False.
    """
    unrelated_pid = 88882
    killed_signals = []

    monkeypatch.setattr(scan_and_livemon, "is_udp_port_free", lambda port, host="127.0.0.1": False)
    monkeypatch.setattr(scan_and_livemon, "get_udp_port_pids", lambda port: [unrelated_pid])
    monkeypatch.setattr(scan_and_livemon, "get_process_cmdline", lambda pid: "/usr/sbin/cupsd -l")

    def mock_kill(pid, sig):
        killed_signals.append((pid, sig))

    monkeypatch.setattr(os, "kill", mock_kill)

    res = scan_and_livemon.safe_verify_or_clear_port(4720)
    assert res is False
    assert len(killed_signals) == 0, "Security Violation: Must never send signals to unrelated processes"


def test_bug101_port_cleanup_without_lsof(monkeypatch):
    """
    Test 4: Cleanup operates cleanly on systems where lsof is missing.
    """
    # Remove lsof from PATH lookup
    monkeypatch.setattr("shutil.which", lambda cmd: None if cmd == "lsof" else "/bin/true")

    # With a free port, it must succeed without referencing lsof
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        test_port = s.getsockname()[1]

    res = scan_and_livemon.safe_verify_or_clear_port(test_port)
    assert res is True


def test_bug101_no_shell_pipelines_in_source():
    """
    Test 5 & 6: Source code verification confirming zero shell=True pipelines
    and no destructive blind kill scripts in scan-and-livemon.py.
    """
    source = (SRC_DIR / "scan-and-livemon.py").read_text()
    assert "shell=True" not in source, "Source must not use shell=True pipelines"
    assert "lsof" not in source, "Source must not reference or assume lsof dependency"
    assert "| xargs kill" not in source, "Source must not execute unvalidated xargs kill pipelines"


# ==============================================================================
# BUG-102 TESTS: Single-SDR Invariant Enforcement
# ==============================================================================

def test_bug102_rejects_numreceivers_greater_than_one():
    """
    Test 1: Explicitly rejects numreceivers > 1 with clear configuration error,
    enforcing that the system cannot pretend multiple physical SDRs exist.
    """
    class MockOpts:
        numreceivers = 2
        rotate = False

    with pytest.raises(ValueError) as excinfo:
        scan_and_livemon.execute_monitor_workflow(MockOpts())
    assert "single RTL-SDR device" in str(excinfo.value)
    assert "numreceivers=2" in str(excinfo.value)


def test_bug102_multiple_frequencies_rotation_disabled_single_process(monkeypatch):
    """
    Test 2: When multiple frequencies are discovered but rotation is disabled,
    exactly ONE grgsm_livemon_headless process is spawned (Case A & C).
    Never multiple concurrent processes.
    """
    class Station:
        def __init__(self, freq, power, mcc=404, mnc=10):
            self.freq = freq
            self.power = power
            self.mcc = mcc
            self.mnc = mnc

    mock_stations = [
        Station(935200000, -45.0),
        Station(938400000, -50.0),
        Station(942000000, -60.0),
    ]

    spawned_cmds = []

    class MockPopen:
        def __init__(self, cmd, **kwargs):
            spawned_cmds.append(cmd)
        def wait(self, timeout=None):
            return 0
        def terminate(self):
            pass

    monkeypatch.setattr(scan_and_livemon, "discover_gsm_frequencies", lambda: mock_stations)
    monkeypatch.setattr(subprocess, "Popen", MockPopen)
    monkeypatch.setattr(scan_and_livemon, "safe_verify_or_clear_port", lambda p: True)

    class MockOpts:
        numreceivers = 1
        rotate = False

    scan_and_livemon.execute_monitor_workflow(MockOpts())

    # Assert exactly 1 process was spawned, targeting the strongest station
    assert len(spawned_cmds) == 1
    assert "-f" in spawned_cmds[0]
    assert spawned_cmds[0][spawned_cmds[0].index("-f") + 1] == "935200000"


def test_bug102_multiple_frequencies_rotation_enabled_sequential(monkeypatch):
    """
    Test 3: In rotation mode (-r), process A must be terminated and waited on
    BEFORE process B is launched. Concurrent active SDR process count is NEVER > 1.
    """
    class Station:
        def __init__(self, freq, power, mcc=404, mnc=10):
            self.freq = freq
            self.power = power
            self.mcc = mcc
            self.mnc = mnc

    mock_stations = [
        Station(935200000, -45.0),
        Station(938400000, -50.0),
    ]

    active_processes = []
    max_concurrent_sdr_processes = 0
    cycle_count = 0

    class MockPopen:
        def __init__(self, cmd, **kwargs):
            nonlocal max_concurrent_sdr_processes
            self.cmd = cmd
            active_processes.append(self)
            max_concurrent_sdr_processes = max(max_concurrent_sdr_processes, len(active_processes))

        def terminate(self):
            pass

        def wait(self, timeout=None):
            if self in active_processes:
                active_processes.remove(self)
            return 0

    monkeypatch.setattr(scan_and_livemon, "discover_gsm_frequencies", lambda: mock_stations)
    monkeypatch.setattr(subprocess, "Popen", MockPopen)
    monkeypatch.setattr(scan_and_livemon, "safe_verify_or_clear_port", lambda p: True)

    # Mock time.sleep to break the rotation loop after 2 hops
    def mock_sleep(seconds):
        nonlocal cycle_count
        cycle_count += 1
        if cycle_count >= 2:
            raise KeyboardInterrupt()

    monkeypatch.setattr(time, "sleep", mock_sleep)

    class MockOpts:
        numreceivers = 1
        rotate = True

    scan_and_livemon.execute_monitor_workflow(MockOpts())

    # Assert that at no time did 2 SDR processes coexist
    assert max_concurrent_sdr_processes == 1, "Single-SDR Invariant Violated: Multiple livemon processes ran concurrently!"
    assert len(active_processes) == 0, "All livemon processes must be cleanly terminated"


def test_bug102_assert_sdr_processes_cannot_coexist_in_source():
    """
    Test 4: AST/Source inspection asserting that scan-and-livemon.py
    does not contain a loop appending un-waited subprocesses.
    """
    source = (SRC_DIR / "scan-and-livemon.py").read_text()
    assert "process_pool.append(subprocess.Popen" not in source, "Source must not maintain a concurrent process_pool"


# ==============================================================================
# BUG-103 TESTS: Atomic SDRManager Mode Preemption Under Lock
# ==============================================================================

def test_bug103_concurrent_mode_preemption_stress(tmp_path, monkeypatch):
    """
    Stress test verifying that concurrent conflicting requests (start_node vs start_imsi)
    are strictly serialized by _lock, never leaving the SDR in an undefined state
    or running two SDR-consuming processes concurrently.
    """
    async def run_stress():
        mgr = SDRManager(base_dir=str(tmp_path))
        test_db = str(tmp_path / "test.db")

        active_sdr_consumers = set()
        max_concurrent_sdr_consumers = 0

        class DummyProc:
            def __init__(self, name):
                self.name = name
                self.pid = 50000 + (1 if name == "gsm_node" else (2 if name == "scan_livemon" else 3))
                self.args = ["dummy"]
                self.returncode = 0
                if name in ("gsm_node", "scan_livemon"):
                    active_sdr_consumers.add(self.name)
                    nonlocal max_concurrent_sdr_consumers
                    max_concurrent_sdr_consumers = max(max_concurrent_sdr_consumers, len(active_sdr_consumers))

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def communicate(self, *args, **kwargs):
                return (b"", b"")

            def poll(self):
                return None

            def terminate(self):
                if self.name in active_sdr_consumers:
                    active_sdr_consumers.remove(self.name)

        def mock_popen(cmd, **kwargs):
            cmd_str = str(cmd)
            name = "gsm_node" if "gsm_node" in cmd_str else ("scan_livemon" if "scan-and-livemon" in cmd_str else "imsi_catcher")
            return DummyProc(name)

        def mock_killpg(pgid, sig):
            active_sdr_consumers.clear()

        async def mock_async_sleep(s):
            pass

        monkeypatch.setattr(subprocess, "Popen", mock_popen)
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess([], 0))
        monkeypatch.setattr(os, "killpg", mock_killpg)
        monkeypatch.setattr(os, "getpgid", lambda pid: pid)
        monkeypatch.setattr(asyncio, "sleep", mock_async_sleep)

        # Fire concurrent alternating mode switch requests
        tasks = [
            mgr.start_spectrum_node(),
            mgr.start_imsi_pipeline(db_path=test_db, rotate=False),
            mgr.start_spectrum_node(),
            mgr.start_imsi_pipeline(db_path=test_db, rotate=False),
            mgr.stop_all(),
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # After stop_all finishes, final state must be clean IDLE
        final_status = mgr.get_status()
        assert final_status["mode"] == SDRMode.IDLE.value
        assert final_status["sdr_locked"] is False
        assert max_concurrent_sdr_consumers <= 1, "Single-SDR Invariant Violated: gsm_node and scan_livemon ran concurrently!"

    asyncio.run(run_stress())



# ==============================================================================
# BUG-104 TESTS: Immediate Assignment Default Target Port
# ==============================================================================

def test_bug104_immediate_assignment_default_port():
    """
    Verifies that immediate_assignment_catcher.py defaults to canonical
    collector port 4733 instead of outdated 4729.
    """
    import immediate_assignment_catcher as iac
    # Inspect option parser default
    # OptionParser is in optparse
    from optparse import OptionParser
    source = (SRC_DIR / "immediate_assignment_catcher.py").read_text()
    assert 'default="4733"' in source or 'default=4733' in source, "Default port must be 4733"
    assert 'default="4729"' not in source and 'default=4729' not in source, "Outdated default port 4729 must be removed"


def test_bug104_synthetic_immediate_assignment_packet_delivery():
    """
    Verifies that synthetic GSMTAP packets can be processed by parse_immediate_assignment.
    """
    import immediate_assignment_catcher as iac

    # Synthetic GSMTAP packet (66 bytes minimum to pass length check 0x41)
    # Channel type != 0x01, Message type 0x3F (Immediate Assignment), assignment_type 0
    raw_pkt = bytearray([0] * 70)
    raw_pkt[0x36] = 0x02  # Not BCCH
    raw_pkt[0x3C] = 0x3F  # Immediate Assignment
    raw_pkt[0x3D] = 0x00  # assignment_type = 0 (Dedicated mode)
    raw_pkt[0x3E] = 0x1B  # sdcch, subchannel, timeslot
    raw_pkt[0x3F] = 0x00  # hopping=no, arfcn high
    raw_pkt[0x40] = 0x32  # arfcn low (50)

    # Must parse without exception
    iac.parse_immediate_assignment(bytes(raw_pkt))


# ==============================================================================
# DOC-003 TEST: Initial Telemetry Metrics Completeness
# ==============================================================================

def test_doc003_initial_telemetry_metrics_schema():
    """
    Verifies that the initial telemetry_data dictionary in api.py contains
    total_bursts with value 0, matching the schema returned by database aggregate queries.
    """
    import api
    metrics = api.telemetry_data["metrics"]
    assert "total_observations" in metrics
    assert "unique_imsis" in metrics
    assert "unique_tmsis" in metrics
    assert "total_bursts" in metrics
    assert metrics["total_bursts"] == 0
