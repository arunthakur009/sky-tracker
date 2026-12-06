"""
tests/test_database.py
----------------------
Unit and concurrency integration tests for skytracker_onboard/database.py.
Verifies canonical path resolution, schema initialization, indexing,
WAL mode concurrency, and aggregate metrics.
"""

import os
import sys
import tempfile
import asyncio
import threading
import sqlite3
import pytest

# Ensure skytracker_onboard is in sys.path
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ONBOARD_DIR = os.path.join(PROJECT_DIR, "skytracker_onboard")
if ONBOARD_DIR not in sys.path:
    sys.path.insert(0, ONBOARD_DIR)

import database


def test_canonical_db_path():
    """Verify that database path resolves to an absolute path."""
    path = database.get_db_path()
    assert os.path.isabs(path)
    assert path.endswith("skytracker_imsis.db")


def test_db_path_override(monkeypatch):
    """Verify SKYTRACKER_DB_PATH environment override."""
    test_path = "/tmp/test_override.db"
    monkeypatch.setenv("SKYTRACKER_DB_PATH", test_path)
    assert database.get_db_path() == test_path


def test_schema_and_indexes(tmp_path):
    """Verify tables and performance indexes are created idempotently."""
    db_file = str(tmp_path / "test_schema.db")
    database.init_db(db_file)

    conn = database.get_connection(db_file)
    cursor = conn.cursor()

    # Check tables
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = {row[0] for row in cursor.fetchall()}
    assert "observations" in tables
    assert "rf_bursts" in tables

    # Check indexes
    cursor.execute("SELECT name FROM sqlite_master WHERE type='index';")
    indexes = {row[0] for row in cursor.fetchall()}
    assert "idx_observations_stamp" in indexes
    assert "idx_observations_imsi" in indexes
    assert "idx_observations_tmsi1" in indexes
    assert "idx_rf_bursts_timestamp" in indexes

    # Verify journal mode
    cursor.execute("PRAGMA journal_mode;")
    mode = cursor.fetchone()[0]
    assert mode.lower() == "wal"

    conn.close()


def test_aggregate_metrics(tmp_path):
    """Verify aggregate metrics calculate actual totals correctly."""
    db_file = str(tmp_path / "test_metrics.db")
    database.init_db(db_file)

    conn = database.get_connection(db_file)
    with conn:
        # Insert 3 observations with 2 unique IMSIs and 2 unique TMSIs
        conn.execute(
            "INSERT INTO observations (stamp, tmsi1, tmsi2, imsi, imsicountry, imsibrand, imsioperator, mcc, mnc, lac, cell) "
            "VALUES ('2026-10-02T10:00:00', '0x12345678', NULL, '404450123456789', 'India', 'Airtel', 'Airtel', 404, 45, 10, 20);"
        )
        conn.execute(
            "INSERT INTO observations (stamp, tmsi1, tmsi2, imsi, imsicountry, imsibrand, imsioperator, mcc, mnc, lac, cell) "
            "VALUES ('2026-10-02T10:01:00', '0x12345678', NULL, '404450123456789', 'India', 'Airtel', 'Airtel', 404, 45, 10, 20);"
        )
        conn.execute(
            "INSERT INTO observations (stamp, tmsi1, tmsi2, imsi, imsicountry, imsibrand, imsioperator, mcc, mnc, lac, cell) "
            "VALUES ('2026-10-02T10:02:00', '0x87654321', NULL, '404450987654321', 'India', 'Jio', 'Jio', 404, 45, 10, 21);"
        )

        # Insert 2 RF bursts
        conn.execute("INSERT INTO rf_bursts (timestamp, frequency, rssi) VALUES ('2026-10-02T10:00:00', 892.0, -12.5);")
        conn.execute("INSERT INTO rf_bursts (timestamp, frequency, rssi) VALUES ('2026-10-02T10:01:00', 894.2, -8.1);")

    metrics = database.get_aggregate_metrics(conn)
    assert metrics["total_observations"] == 3
    assert metrics["unique_imsis"] == 2
    assert metrics["unique_tmsis"] == 2
    assert metrics["total_bursts"] == 2
    conn.close()


def test_concurrent_readers_and_writers(tmp_path):
    """
    Stress-test SQLite concurrency:
    Thread 1: bursts writer
    Thread 2: observations writer
    Thread 3: reader polling queries
    Verifies 0 'database is locked' errors under WAL mode.
    """
    db_file = str(tmp_path / "test_concurrency.db")
    database.init_db(db_file)

    errors = []
    stop_event = threading.Event()
    num_writes = 50

    def bursts_writer():
        try:
            conn = database.get_connection(db_file)
            for i in range(num_writes):
                with conn:
                    conn.execute(
                        "INSERT INTO rf_bursts (timestamp, frequency, rssi) VALUES (datetime('now'), ?, ?)",
                        (890.0 + i, -10.0 + (i % 5)),
                    )
            conn.close()
        except Exception as e:
            errors.append(f"bursts_writer error: {e}")

    def obs_writer():
        try:
            conn = database.get_connection(db_file)
            for i in range(num_writes):
                with conn:
                    conn.execute(
                        "INSERT INTO observations (stamp, tmsi1, imsi, mcc, mnc, lac, cell) VALUES "
                        "(datetime('now'), ?, ?, 404, 45, 100, 200)",
                        (f"0x{i:08x}", f"40445{i:010d}"),
                    )
            conn.close()
        except Exception as e:
            errors.append(f"obs_writer error: {e}")

    def reader():
        try:
            conn = database.get_connection(db_file)
            while not stop_event.is_set():
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM rf_bursts;")
                cursor.fetchone()
                cursor.execute("SELECT * FROM observations ORDER BY stamp DESC LIMIT 10;")
                cursor.fetchall()
            conn.close()
        except Exception as e:
            errors.append(f"reader error: {e}")

    t1 = threading.Thread(target=bursts_writer)
    t2 = threading.Thread(target=obs_writer)
    t3 = threading.Thread(target=reader)

    t3.start()
    t1.start()
    t2.start()

    t1.join()
    t2.join()
    stop_event.set()
    t3.join()

    assert len(errors) == 0, f"Encountered concurrency errors: {errors}"

    # Final check
    conn = database.get_connection(db_file)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM rf_bursts;")
    assert cursor.fetchone()[0] == num_writes
    cursor.execute("SELECT COUNT(*) FROM observations;")
    assert cursor.fetchone()[0] == num_writes
    conn.close()
