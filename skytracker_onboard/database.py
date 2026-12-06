"""
database.py
-----------
Centralized SQLite database configuration, connection management, schema
initialization, indexing, and aggregate metrics for SkyTracker.

Guarantees a single canonical database path across all modules (api.py,
gsm_node.py, simple_IMSI-catcher.py) regardless of current working directory,
and configures WAL mode to eliminate database locking under concurrent load.
"""

import os
import sqlite3
import aiosqlite
from typing import Optional, Dict, Any

# Canonical DB path: always in skytracker_onboard/skytracker_imsis.db
# Can be overridden via SKYTRACKER_DB_PATH environment variable for testing.
DEFAULT_DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "skytracker_imsis.db"))
DB_FILE = os.getenv("SKYTRACKER_DB_PATH", DEFAULT_DB_PATH)


def get_db_path() -> str:
    """Return the absolute path to the canonical SQLite database."""
    return os.getenv("SKYTRACKER_DB_PATH", DEFAULT_DB_PATH)


def configure_sqlite_connection(conn: sqlite3.Connection) -> None:
    """Applies high-concurrency PRAGMAs to an active SQLite connection."""
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=5000;")


def get_connection(db_path: Optional[str] = None, timeout: float = 10.0) -> sqlite3.Connection:
    """
    Creates and returns a synchronous SQLite connection with WAL mode
    and busy timeout configured.
    """
    path = db_path or get_db_path()
    conn = sqlite3.connect(path, timeout=timeout)
    conn.text_factory = str
    configure_sqlite_connection(conn)
    return conn


async def get_async_connection(db_path: Optional[str] = None, timeout: float = 10.0) -> aiosqlite.Connection:
    """
    Creates and returns an asynchronous aiosqlite connection with WAL mode
    and Row factory configured.
    """
    path = db_path or get_db_path()
    db = await aiosqlite.connect(path, timeout=timeout)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA journal_mode=WAL;")
    await db.execute("PRAGMA synchronous=NORMAL;")
    await db.execute("PRAGMA busy_timeout=5000;")
    return db


def init_db(db_path: Optional[str] = None) -> None:
    """
    Initializes database tables and performance indexes idempotently.
    """
    path = db_path or get_db_path()
    conn = get_connection(path)
    try:
        with conn:
            # 1. Observations Table (Cellular Identities)
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS observations (
                    stamp DATETIME,
                    tmsi1 TEXT,
                    tmsi2 TEXT,
                    imsi TEXT,
                    imsicountry TEXT,
                    imsibrand TEXT,
                    imsioperator TEXT,
                    mcc INTEGER,
                    mnc INTEGER,
                    lac INTEGER,
                    cell INTEGER
                );
                """
            )

            # 2. RF Bursts Table (GSM Uplink Energy Spikes)
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS rf_bursts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp DATETIME,
                    frequency REAL,
                    rssi REAL
                );
                """
            )

            # 3. Performance Indexes for Query Acceleration
            conn.execute("CREATE INDEX IF NOT EXISTS idx_observations_stamp ON observations(stamp DESC);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_observations_imsi ON observations(imsi);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_observations_tmsi1 ON observations(tmsi1);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_rf_bursts_timestamp ON rf_bursts(timestamp DESC);")
    finally:
        conn.close()


def get_aggregate_metrics(conn: sqlite3.Connection) -> Dict[str, int]:
    """
    Queries actual database totals for dashboard metric cards.
    Avoids client-side limit clamping.
    """
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM observations;")
    total_obs = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(DISTINCT imsi) FROM observations WHERE imsi IS NOT NULL AND imsi != '';")
    unique_imsis = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(DISTINCT tmsi1) FROM observations WHERE tmsi1 IS NOT NULL AND tmsi1 != '';")
    unique_tmsis = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM rf_bursts;")
    total_bursts = cursor.fetchone()[0]

    return {
        "total_observations": total_obs,
        "unique_imsis": unique_imsis,
        "unique_tmsis": unique_tmsis,
        "total_bursts": total_bursts,
    }


async def get_async_aggregate_metrics(db: aiosqlite.Connection) -> Dict[str, int]:
    """
    Asynchronously queries actual database totals for dashboard metric cards.
    Avoids client-side limit clamping.
    """
    c1 = await db.execute("SELECT COUNT(*) FROM observations;")
    total_obs = (await c1.fetchone())[0]

    c2 = await db.execute("SELECT COUNT(DISTINCT imsi) FROM observations WHERE imsi IS NOT NULL AND imsi != '';")
    unique_imsis = (await c2.fetchone())[0]

    c3 = await db.execute("SELECT COUNT(DISTINCT tmsi1) FROM observations WHERE tmsi1 IS NOT NULL AND tmsi1 != '';")
    unique_tmsis = (await c3.fetchone())[0]

    try:
        c4 = await db.execute("SELECT COUNT(*) FROM rf_bursts;")
        total_bursts = (await c4.fetchone())[0]
    except Exception:
        total_bursts = 0

    return {
        "total_observations": total_obs,
        "unique_imsis": unique_imsis,
        "unique_tmsis": unique_tmsis,
        "total_bursts": total_bursts,
    }

