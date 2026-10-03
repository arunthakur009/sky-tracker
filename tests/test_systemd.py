import os
from pathlib import Path

SYSTEMD_DIR = Path(__file__).resolve().parent.parent / "skytracker_onboard" / "systemd"


def test_systemd_units_no_hardcoded_user_or_paths():
    """Verify BUG-008 fix: Systemd units must not contain hardcoded '/home/arun/' or 'User=arun'."""
    assert SYSTEMD_DIR.exists()
    service_files = list(SYSTEMD_DIR.glob("*.service"))
    assert len(service_files) >= 3, "Expected at least skytracker-api@, gsm, and logger services"

    for s_file in service_files:
        content = s_file.read_text()
        assert "/home/arun/" not in content, f"Hardcoded /home/arun/ path found in {s_file.name}"
        assert "User=arun\n" not in content, f"Hardcoded User=arun found in {s_file.name}"


def test_skytracker_api_service_architecture():
    """Verify BUG-008: skytracker-api is the primary service and depends on mosquitto."""
    api_service = SYSTEMD_DIR / "skytracker-api@.service"
    assert api_service.exists()
    content = api_service.read_text()

    assert "After=network.target mosquitto.service" in content
    assert "Wants=mosquitto.service" in content
    assert "User=%I" in content
    assert "WantedBy=multi-user.target" in content


def test_skytracker_gsm_prevents_boot_contention():
    """Verify BUG-009: Standalone gsm_node is not enabled by default in multi-user.target."""
    gsm_service = SYSTEMD_DIR / "skytracker-gsm.service"
    assert gsm_service.exists()
    content = gsm_service.read_text()

    # Must NOT be enabled in multi-user target to prevent SDR locking
    assert "WantedBy=multi-user.target" not in content
    assert "UNVERIFIED — Raspberry Pi required" in content
