# SkyTracker — Comprehensive Regression Report

**Branch:** `fix/systematic-stabilization`  
**Execution Date:** 2026-10-04  
**Test Runner:** `pytest 7.4.4` under Python 3.12.3  
**Total Automated Tests:** 43 passed (100% pass rate)  
**Execution Time:** 27.28 seconds  

---

## 1. Regression Test Summary by Module

| Test Module | Tests | Status | Scope & Protected Capabilities |
| :--- | :---: | :---: | :--- |
| [`tests/test_api.py`](file:///home/arunthakur/sky-tracker/tests/test_api.py) | 10 | **PASS** | Canonical `/api/...` and legacy route aliases (`/status`, `/start`, `/stop`, `/data/imsis`, `/data/bursts`, `/health`), observation data contracts, and local vendor asset serving (zero external CDNs). |
| [`tests/test_database.py`](file:///home/arunthakur/sky-tracker/tests/test_database.py) | 5 | **PASS** | Canonical database path resolution independent of CWD, WAL mode configuration, indexes, aggregate queries, and multi-threaded concurrency (0 lock errors). |
| [`tests/test_gsm_pipeline.py`](file:///home/arunthakur/sky-tracker/tests/test_gsm_pipeline.py) | 4 | **PASS** | GSMTAP header parsing, defensive malformed payload handling, BCCH Cell ID decoding, and loopback UDP packet delivery on `127.0.0.1:4733`. |
| [`tests/test_hardware_sdr.py`](file:///home/arunthakur/sky-tracker/tests/test_hardware_sdr.py) | 3 | **PASS** | Physical RTL-SDR Blog V4 detection, Rafael Micro R828D tuner confirmation, raw RF IQ sample acquisition at 900 MHz, and graceful software mock absence detection. |
| [`tests/test_metrics.py`](file:///home/arunthakur/sky-tracker/tests/test_metrics.py) | 7 | **PASS** | Database metric scaling across 0, 1, 49, 50, 51, 500, and 5000 records; verifies that `limit=50` does not clamp the total observations metric. |
| [`tests/test_mqtt.py`](file:///home/arunthakur/sky-tracker/tests/test_mqtt.py) | 2 | **PASS** | RF burst telemetry JSON serialization and live loopback pub/sub over local Mosquitto broker (`127.0.0.1:1883`). |
| [`tests/test_sdr_manager.py`](file:///home/arunthakur/sky-tracker/tests/test_sdr_manager.py) | 3 | **PASS** | Single-SDR state machine (`IDLE`, `SPECTRUM_SWEEPING`, `GSM_SCANNING`, `GSM_LIVEMON`, `IMSI_PIPELINE`), mutual exclusion, preemption, and process group cleanup. |
| [`tests/test_e2e_integration.py`](file:///home/arunthakur/sky-tracker/tests/test_e2e_integration.py) | 1 | **PASS** | End-to-end API lifecycle: mode switching from IMSI pipeline to spectrum node, verifying automatic preemption, radio release, and clean shutdown. |
| [`tests/test_startup.py`](file:///home/arunthakur/sky-tracker/tests/test_startup.py) | 1 | **PASS** | Validates startup scripts exist, have executable permissions, resolve paths via `BASH_SOURCE[0]`, and clean PID locks on exit. |
| [`tests/test_systemd.py`](file:///home/arunthakur/sky-tracker/tests/test_systemd.py) | 3 | **PASS** | Validates systemd unit files contain no hardcoded `/home/arun/` paths, `skytracker-api` is primary service, and `skytracker-gsm` is omitted from multi-user boot target. |
| [`tests/test_updater.py`](file:///home/arunthakur/sky-tracker/tests/test_updater.py) | 1 | **PASS** | Absolute resolution of carrier code updater script using active `sys.executable` in background tasks. |
| [`tests/test_wifi_ap.py`](file:///home/arunthakur/sky-tracker/tests/test_wifi_ap.py) | 3 | **PASS** | Validates dynamic wireless adapter detection, argument override support, and clear diagnostics on non-existent interfaces. |

---

## 2. Regression Verification Checklist

- [x] **Syntax Integrity:** All Python code passes clean AST compilation without errors or deprecated constructs.
- [x] **Dependency Imports:** System GNU Radio, gr-gsm, and PyPI dependencies import cleanly inside the reproducible virtualenv.
- [x] **Single-SDR Protection:** No code path permits concurrent execution of `gsm_node.py` and `scan-and-livemon.py`.
- [x] **Database Safety:** SQLite operates exclusively in WAL mode with a 5000ms busy timeout; stress-tested against concurrent read/write transactions.
- [x] **Zero CDNs:** The web dashboard has 0 external runtime dependencies; Leaflet JS, CSS, and images are served locally.
- [x] **Working Directory Independence:** All scripts (`start.sh`, `reset_sdr.sh`, `api.py`, `database.py`) function identically regardless of CWD.
- [x] **Field Usability:** UI displays explicit offline notifications when internet map tiles cannot be fetched without breaking subscriber observation display.
