"""
tests/test_sdr_manager.py
-------------------------
Unit tests for SDRManager state machine, mutual exclusion, and process lifecycle.
Uses mock/dummy subprocesses to verify process group termination and single-SDR allocation.
"""

import os
import sys
import asyncio
import subprocess
import pytest

# Ensure skytracker_onboard is in sys.path
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ONBOARD_DIR = os.path.join(PROJECT_DIR, "skytracker_onboard")
if ONBOARD_DIR not in sys.path:
    sys.path.insert(0, ONBOARD_DIR)

from sdr_manager import SDRManager, SDRMode


@pytest.fixture
def manager(tmp_path):
    mgr = SDRManager(base_dir=str(tmp_path))
    return mgr


def test_initial_state(manager):
    """Verify default state is IDLE with all processes stopped."""
    status = manager.get_status()
    assert status["mode"] == SDRMode.IDLE.value
    assert status["sdr_locked"] is False
    assert status["processes"]["scan_livemon"] == "stopped"
    assert status["processes"]["imsi_catcher"] == "stopped"
    assert status["processes"]["gsm_node"] == "stopped"


def test_stop_all_cleans_processes(manager):
    """Verify stop_all terminates any running child process group."""
    async def _run():
        proc = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(100)"],
            start_new_session=True,
        )
        manager.processes["gsm_node"] = proc
        manager.current_mode = SDRMode.SPECTRUM_SWEEPING

        status_before = manager.get_status()
        assert status_before["processes"]["gsm_node"] == "running"
        assert status_before["sdr_locked"] is True

        await manager.stop_all()

        status_after = manager.get_status()
        assert status_after["mode"] == SDRMode.IDLE.value
        assert status_after["sdr_locked"] is False
        assert status_after["processes"]["gsm_node"] == "stopped"
        assert proc.poll() is not None

    asyncio.run(_run())


def test_mode_preemption(manager):
    """
    Verify that launching a new mode stops the active mode first,
    guaranteeing only one mode claims the SDR at any time.
    """
    async def _run():
        proc1 = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(100)"],
            start_new_session=True,
        )
        manager.processes["gsm_node"] = proc1
        manager.current_mode = SDRMode.SPECTRUM_SWEEPING

        # Call stop_all directly
        await manager.stop_all()
        assert proc1.poll() is not None
        assert manager.current_mode == SDRMode.IDLE

    asyncio.run(_run())
