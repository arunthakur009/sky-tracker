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

database.init_db(api.DB_FILE)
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


def test_observation_data_contract_synchronization():
    """Verify BUG-004 fix: Observations return synchronized imsioperator/imsibrand and operator/description aliases."""
    database.init_db(api.DB_FILE)
    conn = database.get_connection(api.DB_FILE)
    try:
        conn.execute("""
            INSERT INTO observations (stamp, tmsi1, tmsi2, imsi, imsicountry, imsibrand, imsioperator, mcc, mnc, lac, cell)
            VALUES ('2026-10-03 12:00:00', '1234ABCD', '', '404450123456789', 'India', 'Bharti Airtel', 'Airtel India', '404', '45', '5501', '1204')
        """)
        conn.commit()
    finally:
        conn.close()

    res = client.get("/api/data/imsis?limit=1")
    assert res.status_code == 200
    imsis = res.json()["imsis"]
    assert len(imsis) > 0
    row = imsis[0]
    
    # Contract validation
    assert row["imsi"] == "404450123456789"
    assert row["imsioperator"] == "Airtel India"
    assert row["imsibrand"] == "Bharti Airtel"
    # Frontend aliases
    assert row["operator"] == "Airtel India"
    assert row["description"] == "Bharti Airtel"
    assert str(row["lac"]) == "5501"
    assert str(row["cell"]) == "1204"
    assert row["tmsi1"] == "1234ABCD"


def test_offline_dashboard_assets_and_zero_cdn_dependencies():
    """Verify BUG-010: Dashboard assets are bundled locally with 0 external CDN dependencies."""
    # 1. Main dashboard root serves index.html
    r_index = client.get("/")
    assert r_index.status_code == 200
    html_content = r_index.text

    # 2. Check for absence of runtime external CDN resource links in <head>
    assert "googleapis.com" not in html_content
    assert "unpkg.com" not in html_content
    assert "cdnjs.cloudflare.com" not in html_content

    # 3. Check that local vendor assets are properly served
    r_leaflet_js = client.get("/vendor/leaflet/leaflet.js")
    assert r_leaflet_js.status_code == 200
    assert len(r_leaflet_js.content) > 50000

    r_leaflet_css = client.get("/vendor/leaflet/leaflet.css")
    assert r_leaflet_css.status_code == 200
    assert len(r_leaflet_css.content) > 5000

    r_marker = client.get("/vendor/leaflet/images/marker-icon.png")
    assert r_marker.status_code == 200
    assert r_marker.headers["content-type"].startswith("image/")

