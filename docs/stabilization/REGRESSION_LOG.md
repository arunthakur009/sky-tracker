# SkyTracker Stabilization Regression Log

This log tracks regression verification across each phase of the systematic stabilization.

---

## Baseline State
* Date: 2026-10-02
* Initial Commit: `d5e61c1`
* RTL-SDR Blog V4: Verified working on raw `rtl_test` and `rtl_power`.
* Mosquitto Broker: Verified active on `127.0.0.1:1883`.
* Python 3.12: Core libraries verified.

## Phase 1 — Foundation & Repository Hygiene (BUG-007)
* Status: PASS
* Actions:
  - Created `.gitignore` excluding `venv/`, `*.pyc`, `*.db`, `logs/`, etc.
  - Rebuilt virtualenv using `python3 -m venv --system-site-packages` to eliminate broken foreign aarch64 binaries and hardcoded `/home/arun/` shebangs.
  - Updated `requirements.txt` with `beautifulsoup4` and `pytest`.
  - Created `skytracker_onboard/install_dependencies.sh` for reproducible setup.
* Verification:
  - `uvicorn --version`: 0.54.0
  - `pip --version`: 26.2.1
  - All critical modules imported successfully in venv: `fastapi`, `uvicorn`, `aiosqlite`, `scapy`, `paho.mqtt.client`, `bs4`, `gnuradio`, `gnuradio.gsm`, `osmosdr`.

## Phase 2 — Database Architecture (BUG-002, BUG-013, Indexing)
* Status: PASS
* Actions:
  - Created centralized `skytracker_onboard/database.py` with canonical `DB_FILE` resolution independent of CWD.
  - Enabled SQLite WAL mode (`PRAGMA journal_mode=WAL;`), normal synchrony, and `busy_timeout=5000` for all sync and async connections.
  - Added indexes: `idx_observations_stamp`, `idx_observations_imsi`, `idx_observations_tmsi1`, `idx_rf_bursts_timestamp`.
  - Added aggregate metrics querying (`get_aggregate_metrics`) to support reliable dashboard counts.
  - Updated `gsm_node.py`, `simple_IMSI-catcher.py`, and `api.py` to use `database.py`.
  - Created automated test suite `tests/test_database.py`.
* Verification:
  - `pytest tests/test_database.py`: 5 passed in 0.13s.
  - Multi-threaded concurrency stress test (burst writer + obs writer + polling reader) completed with 0 errors.
  - Verified path resolution from both repo root and `skytracker_onboard/`.
