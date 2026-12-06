import os
import shutil
import subprocess
import pytest
from pathlib import Path


def is_rtlsdr_connected():
    """Detect if an RTL-SDR device is physically available."""
    if not shutil.which("rtl_test"):
        return False
    try:
        res = subprocess.run(["rtl_test", "-t"], capture_output=True, text=True, timeout=3)
        return "Found 1 device" in res.stdout or "Found 1 device" in res.stderr or "RTL-SDR Blog" in res.stderr or "RTL-SDR Blog" in res.stdout
    except Exception:
        return False


# ------------------------------------------------------------------------------
# REAL HARDWARE TESTS (Run only when RTL-SDR hardware is present)
# ------------------------------------------------------------------------------

@pytest.mark.skipif(not is_rtlsdr_connected(), reason="REAL HARDWARE TEST: RTL-SDR Blog V4 not detected")
def test_real_hardware_rtlsdr_detection():
    """
    REAL HARDWARE TEST:
    Verifies detection of the RTL-SDR Blog V4, Generic RTL2832U OEM, and Rafael Micro R828D tuner.
    """
    res = subprocess.run(["rtl_test", "-t"], capture_output=True, text=True, timeout=4)
    combined = res.stdout + res.stderr
    assert "RTLSDRBlog, Blog V4" in combined or "RTL-SDR Blog V4 Detected" in combined
    assert "R828D" in combined or "Rafael Micro" in combined


@pytest.mark.skipif(not is_rtlsdr_connected(), reason="REAL HARDWARE TEST: RTL-SDR Blog V4 not detected")
def test_real_hardware_tuning_and_iq_acquisition(tmp_path):
    """
    REAL HARDWARE TEST:
    Acquires real RF samples at 900 MHz (GSM uplink/downlink band) using Blog V4.
    """
    out_file = str(tmp_path / "test_iq_samples.raw")
    # Capture 204,800 samples (~100ms of IQ data at 2.048 MS/s)
    cmd = ["rtl_sdr", "-f", "900000000", "-s", "2048000", "-n", "204800", out_file]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)

    assert os.path.exists(out_file)
    file_size = os.path.getsize(out_file)
    assert file_size > 0, "Captured IQ file must not be empty"


# ------------------------------------------------------------------------------
# MOCK & SIMULATED TESTS (Software-only, always runnable without hardware)
# ------------------------------------------------------------------------------

def test_mock_sdr_device_absence(monkeypatch):
    """
    MOCK TEST:
    Verifies that system gracefully detects when an SDR is absent or missing.
    """
    monkeypatch.setattr("shutil.which", lambda tool: None if "rtl" in tool else "/bin/true")
    assert not is_rtlsdr_connected()
