import os
import sys
import time
import pytest
from pathlib import Path
from starlette.testclient import TestClient

BASE_DIR = Path(__file__).resolve().parent.parent / "skytracker_onboard"
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import api
import database
from sdr_manager import SDRMode

client = TestClient(api.app)


def test_e2e_single_sdr_lifecycle_and_preemption():
    """
    Phase 16 End-to-End Test:
    Verifies that the single SDR is arbitrated by SDRManager through the API:
    IDLE -> Start Node -> Spectrum Mode -> Preemption by IMSI mode -> Stop -> IDLE.
    Ensures zero concurrent device contention.
    """
    # 1. Verify initial status
    r_status = client.get("/api/status")
    assert r_status.status_code == 200
    assert r_status.json()["mode"] in [SDRMode.IDLE.value, SDRMode.STOPPING.value]

    # 2. Stop everything first to ensure pristine state
    r_stop = client.post("/api/stop")
    assert r_stop.status_code == 200
    assert client.get("/api/status").json()["mode"] == SDRMode.IDLE.value
    assert not client.get("/api/status").json()["sdr_locked"]

    # 3. Request Mode Switch to IMSI Tracking
    # Note: In CI/test environment without cell coverage, scan_livemon starts and acquires SDR lock
    r_start = client.post("/api/start/imsi")
    assert r_start.status_code == 200
    time.sleep(0.5)

    status_imsi = client.get("/api/status").json()
    assert status_imsi["mode"] in [SDRMode.IMSI_PIPELINE.value, SDRMode.GSM_SCANNING.value]
    assert status_imsi["sdr_locked"] is True

    # 4. Request Preemption to Node Mode (Spectrum Sweeping)
    # SDRManager must stop IMSI pipeline first before launching GSM node
    r_node = client.post("/api/start/node")
    assert r_node.status_code == 200
    time.sleep(0.5)

    status_node = client.get("/api/status").json()
    assert status_node["mode"] == SDRMode.SPECTRUM_SWEEPING.value
    assert status_node["sdr_locked"] is True
    assert status_node["status"]["scan_livemon"] == "stopped"

    # 5. Clean teardown
    r_final_stop = client.post("/api/stop")
    assert r_final_stop.status_code == 200
    time.sleep(0.5)

    status_final = client.get("/api/status").json()
    assert status_final["mode"] == SDRMode.IDLE.value
    assert status_final["sdr_locked"] is False
    assert all(state == "stopped" for state in status_final["status"].values())
