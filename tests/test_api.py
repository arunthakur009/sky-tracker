import os
import sys
import pytest
from pathlib import Path
from starlette.testclient import TestClient

# Ensure skytracker_onboard is in sys.path
BASE_DIR = Path(__file__).resolve().parent.parent / "skytracker_onboard"
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import api
import database

client = TestClient(api.app)


def test_api_health_canonical_and_legacy():
    """Verify /api/health and legacy /health alias return identical responses."""
    r1 = client.get("/api/health")
    assert r1.status_code == 200
    assert r1.json() == {"status": "ok", "api": "active"}

    r2 = client.get("/health")
    assert r2.status_code == 200
    assert r2.json() == {"status": "ok", "api": "active"}


def test_api_status_canonical_and_legacy():
    """Verify /api/status and legacy /status alias return SDR state."""
    r1 = client.get("/api/status")
    assert r1.status_code == 200
    data1 = r1.json()
    assert "status" in data1
    assert "mode" in data1
    assert "sdr_locked" in data1

    r2 = client.get("/status")
    assert r2.status_code == 200
    data2 = r2.json()
    assert data2["mode"] == data1["mode"]


def test_api_ping_and_debug():
    """Verify /api/ping and /api/debug endpoints."""
    r_ping = client.get("/api/ping")
    assert r_ping.status_code == 200
    assert r_ping.json() == {"ping": "pong"}

    r_debug = client.get("/api/debug")
    assert r_debug.status_code == 200
    assert r_debug.json()["status"] == "alive"
    assert r_debug.json()["prefix"] == "/api"


def test_api_data_imsis_and_legacy():
    """Verify /api/data/imsis and /data/imsis work without 404/405 errors."""
    r1 = client.get("/api/data/imsis?limit=10")
    assert r1.status_code == 200
    assert "imsis" in r1.json()
    assert isinstance(r1.json()["imsis"], list)

    r2 = client.get("/data/imsis?limit=10")
    assert r2.status_code == 200
    assert "imsis" in r2.json()
    assert isinstance(r2.json()["imsis"], list)


def test_api_data_bursts_and_legacy():
    """Verify /api/data/bursts and /data/bursts return JSON lists."""
    r1 = client.get("/api/data/bursts?limit=5")
    assert r1.status_code == 200
    assert "bursts" in r1.json()

    r2 = client.get("/data/bursts?limit=5")
    assert r2.status_code == 200
    assert "bursts" in r2.json()


def test_api_refresh_cache():
    """Verify /api/refresh returns telemetry data structure."""
    r = client.get("/api/refresh")
    assert r.status_code == 200
    data = r.json()
    assert "status" in data
    assert "metrics" in data
    assert "total_observations" in data["metrics"]


def test_api_logs():
    """Verify /api/logs returns log lines."""
    r = client.get("/api/logs?lines=10")
    assert r.status_code == 200
    assert "logs" in r.json()
    assert isinstance(r.json()["logs"], list)


def test_api_stop_endpoint():
    """Verify /api/stop and /stop endpoints."""
    r = client.post("/api/stop")
    assert r.status_code == 200
    assert "stopped cleanly" in r.json()["message"]

    r_legacy = client.post("/stop")
    assert r_legacy.status_code == 200
    assert "stopped cleanly" in r_legacy.json()["message"]
