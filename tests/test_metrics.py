import os
import sys
import pytest
import sqlite3
from pathlib import Path
from starlette.testclient import TestClient

BASE_DIR = Path(__file__).resolve().parent.parent / "skytracker_onboard"
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import database
import api


@pytest.fixture
def temp_metrics_db(tmp_path, monkeypatch):
    """Creates an isolated database for metric scaling tests."""
    db_file = str(tmp_path / "test_metrics_scale.db")
    database.init_db(db_file)
    monkeypatch.setattr(api, "DB_FILE", db_file)
    monkeypatch.setattr(database, "DEFAULT_DB_PATH", db_file)
    return db_file


@pytest.mark.parametrize("record_count,expected_unique_imsis,expected_unique_tmsis", [
    (0, 0, 0),
    (1, 1, 1),
    (49, 49, 49),
    (50, 50, 50),
    (51, 51, 51),
    (500, 500, 500),
    (5000, 5000, 5000),
])
def test_aggregate_metrics_scaling(temp_metrics_db, record_count, expected_unique_imsis, expected_unique_tmsis):
    """
    Verify BUG-011: Database aggregate metrics must accurately report totals across
    all scale tiers (0, 1, 49, 50, 51, 500, 5000) and must not be clamped by query limits.
    """
    conn = database.get_connection(temp_metrics_db)
    try:
        # Clear any existing observations
        conn.execute("DELETE FROM observations;")

        if record_count > 0:
            # Batch insert observations
            records = [
                (
                    f"2026-10-03 12:{i % 60:02d}:{i % 60:02d}",
                    f"TMSI_{i:06d}",
                    "",
                    f"40445{i:010d}",
                    "India",
                    "Airtel",
                    "Bharti Airtel",
                    404,
                    45,
                    5501,
                    1204
                )
                for i in range(record_count)
            ]
            conn.executemany("""
                INSERT INTO observations (stamp, tmsi1, tmsi2, imsi, imsicountry, imsibrand, imsioperator, mcc, mnc, lac, cell)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, records)
        conn.commit()

        # 1. Direct DB Aggregate Metrics Check
        metrics = database.get_aggregate_metrics(conn)
        assert metrics["total_observations"] == record_count
        assert metrics["unique_imsis"] == expected_unique_imsis
        assert metrics["unique_tmsis"] == expected_unique_tmsis

    finally:
        conn.close()

    # 2. API Endpoint Check (verifying limit=50 does NOT clamp total_observations)
    client = TestClient(api.app)
    res = client.get("/api/data/imsis?limit=50")
    assert res.status_code == 200
    data = res.json()

    # Result rows must respect the limit
    expected_returned_rows = min(record_count, 50)
    assert len(data["imsis"]) == expected_returned_rows

    # Aggregate metric MUST reflect the true database total, never clamped to 50
    assert "metrics" in data
    assert data["metrics"]["total_observations"] == record_count
    assert data["metrics"]["unique_imsis"] == expected_unique_imsis
