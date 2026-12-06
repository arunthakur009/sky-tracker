import os
import subprocess
from pathlib import Path

SETUP_AP_SCRIPT = Path(__file__).resolve().parent.parent / "skytracker_onboard" / "setup_ap.sh"


def test_setup_ap_script_exists_and_executable():
    """Verify BUG-012: setup_ap.sh exists and is executable."""
    assert SETUP_AP_SCRIPT.exists()
    assert os.access(SETUP_AP_SCRIPT, os.X_OK)


def test_setup_ap_no_hardcoded_wlan0_in_con_add():
    """Verify BUG-012: setup_ap.sh does not hardcode 'ifname wlan0' in nmcli con add."""
    content = SETUP_AP_SCRIPT.read_text()
    assert 'ifname wlan0' not in content, "Hardcoded 'ifname wlan0' found in setup_ap.sh"
    assert 'WLAN_IF="${1:-}"' in content
    assert 'UNVERIFIED — Raspberry Pi required' in content


def test_setup_ap_fails_cleanly_on_nonexistent_interface():
    """Verify BUG-012: setup_ap.sh produces a clear error when passed an invalid interface."""
    res = subprocess.run(
        [str(SETUP_AP_SCRIPT), "nonexistent_wlan_999"],
        capture_output=True,
        text=True
    )
    assert res.returncode != 0
    assert "does not exist in /sys/class/net/" in res.stderr
