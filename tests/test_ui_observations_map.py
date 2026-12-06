"""
tests/test_ui_observations_map.py
---------------------------------
Focused regression tests for UI fixes:
1. RF Observation Locator map: Key-free OpenStreetMap tile provider, dark CSS filter,
   no broken CARTO API key dependencies, and location unavailable state.
2. Scan Results table: Complete 12-column layout, scroll wrapper, non-truncated
   results scaling across 10, 50, and 100+ observations without clamping.
"""

import os
import sys
import pytest
from pathlib import Path
from starlette.testclient import TestClient

BASE_DIR = Path(__file__).resolve().parent.parent / "skytracker_onboard"
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import database
import api


@pytest.fixture
def isolated_obs_db(tmp_path, monkeypatch):
    """Creates a temporary isolated SQLite database for observation scale tests."""
    db_file = str(tmp_path / "test_ui_obs.db")
    database.init_db(db_file)
    monkeypatch.setattr(api, "DB_FILE", db_file)
    monkeypatch.setattr(database, "DEFAULT_DB_PATH", db_file)
    return db_file


def test_map_tile_configuration_and_no_carto_api_key():
    """
    Verify RF Observation Locator uses key-free OpenStreetMap tiles,
    has zero CARTO API key dependencies, and provides location notices.
    """
    script_path = Path(__file__).resolve().parent.parent / "web_dashboard" / "script.js"
    html_path = Path(__file__).resolve().parent.parent / "web_dashboard" / "index.html"
    css_path = Path(__file__).resolve().parent.parent / "web_dashboard" / "style.css"

    script_content = script_path.read_text(encoding="utf-8")
    html_content = html_path.read_text(encoding="utf-8")
    css_content = css_path.read_text(encoding="utf-8")

    # 1. No broken CARTO basemap requiring API keys
    assert "basemaps.cartocdn.com" not in script_content

    # 2. Key-free OpenStreetMap tile layer configured
    assert "tile.openstreetmap.org" in script_content
    assert "OpenStreetMap" in script_content

    # 3. Location unavailable notice present in modal
    assert "map-location-notice" in html_content
    assert "map-offline-banner" in html_content

    # 4. Dark theme tile styling present
    assert ".map-container .leaflet-tile-pane" in css_content
    assert "filter: invert(100%)" in css_content


def test_scan_table_structure_and_scroll_wrapper():
    """
    Verify Captured Signals table includes all 12 backend-supplied columns,
    a scroll wrapper to support large datasets, and a row count indicator.
    """
    html_path = Path(__file__).resolve().parent.parent / "web_dashboard" / "index.html"
    css_path = Path(__file__).resolve().parent.parent / "web_dashboard" / "style.css"

    html_content = html_path.read_text(encoding="utf-8")
    css_content = css_path.read_text(encoding="utf-8")

    # 1. Scroll wrapper present for both horizontal and vertical scrolling
    assert "table-scroll-wrapper" in html_content
    assert ".table-scroll-wrapper" in css_content

    # 2. All 12 observation columns defined in table header
    expected_headers = [
        "Timestamp",
        "Subscriber ID",
        "IMSI",
        "TMSI-1",
        "TMSI-2",
        "MCC",
        "MNC",
        "LAC",
        "Cell ID",
        "Operator",
        "Brand / Network",
        "Country",
    ]
    for header in expected_headers:
        assert f"<th>{header}</th>" in html_content

    # 3. Table row counter element present
    assert 'id="table-row-count"' in html_content


@pytest.mark.parametrize("record_count", [10, 50, 120])
def test_observation_scale_rendering(isolated_obs_db, record_count):
    """
    Verify backend returns ALL observations for 10, 50, and 100+ records,
    proving that results are not clamped to 2 rows or limited by small ceilings.
    """
    conn = database.get_connection(isolated_obs_db)
    try:
        conn.execute("DELETE FROM observations;")
        # Generate synthetic anonymized observations
        records = [
            (
                f"2026-10-07 01:{i % 60:02d}:{(i * 3) % 60:02d}",
                f"TMSI_{i:04X}",
                f"TMSI2_{i:04X}" if i % 2 == 0 else "",
                f"00101{i:010d}" if i % 3 != 0 else "",  # Test network MCC 001
                "Test Country",
                "Synthetic Brand",
                "Synthetic Operator",
                1,
                1,
                1000 + (i % 5),
                2000 + (i % 10),
            )
            for i in range(record_count)
        ]
        conn.executemany("""
            INSERT INTO observations (stamp, tmsi1, tmsi2, imsi, imsicountry, imsibrand, imsioperator, mcc, mnc, lac, cell)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, records)
        conn.commit()
    finally:
        conn.close()

    client = TestClient(api.app)

    # Fetch observations via API endpoint with high limit to capture all session records
    res = client.get(f"/api/data/imsis?limit={record_count}")
    assert res.status_code == 200
    data = res.json()

    assert "imsis" in data
    assert len(data["imsis"]) == record_count
    assert data["metrics"]["total_observations"] == record_count

    # Check first record has all expected fields preserved
    sample = data["imsis"][0]
    expected_fields = [
        "stamp", "imsi", "tmsi1", "tmsi2", "imsicountry",
        "imsioperator", "imsibrand", "operator", "description",
        "mcc", "mnc", "lac", "cell", "id"
    ]
    for field in expected_fields:
        assert field in sample


def test_observation_coordinates_passthrough():
    """
    Verify format_observation_record preserves optional latitude/longitude
    coordinates when present in an observation dictionary.
    """
    raw_obs = {
        "stamp": "2026-10-07 02:00:00",
        "imsi": "001010000000001",
        "tmsi1": "0xABCD",
        "tmsi2": "",
        "mcc": 1,
        "mnc": 1,
        "lac": 500,
        "cell": 100,
        "imsioperator": "Test Net",
        "imsibrand": "Test Brand",
        "lat": 31.6862,
        "lon": 76.5213,
    }
    formatted = api.format_observation_record(raw_obs)
    assert formatted["lat"] == 31.6862
    assert formatted["lon"] == 76.5213
    assert formatted["imsi"] == "001010000000001"
