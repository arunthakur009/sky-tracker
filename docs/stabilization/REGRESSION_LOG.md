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
## Phase 3 — SDR Resource Management (BUG-009)
* Status: PASS
* Actions:
  - Created `skytracker_onboard/sdr_manager.py` enforcing single-SDR mutual exclusion and a defined state machine (`IDLE`, `SPECTRUM_SWEEPING`, `GSM_SCANNING`, `GSM_LIVEMON`, `IMSI_PIPELINE`, `STOPPING`).
  - Implemented preemption: starting a new mode automatically terminates any active mode first, releases hardware, and waits for settling.
  - Implemented shutdown hooks: API lifespan calls `sdr_manager.stop_all()` to ensure no background radio processes are orphaned on exit.
  - Integrated `sdr_manager` into `api.py` (`/api/status`, `/api/start/imsi`, `/api/start/node`, `/api/stop`).
  - Added automated test suite `tests/test_sdr_manager.py`.
* Verification:
  - `pytest tests/test_sdr_manager.py`: 3 passed in 3.05s.
  - `api.py` syntax and import checks passed.

## Phase 4 — GSM Pipeline Repair (BUG-001)
* Status: PASS
* Actions:
  - Fixed `scan-and-livemon.py`: eliminated `force_clear_port(4733)` which was killing `simple_IMSI-catcher.py`. Configured livemon internal server port to 4720 (`--serverport=4720`) and collector destination to `127.0.0.1:4733` (`--collector=127.0.0.1 --collectorport=4733`).
  - Fixed `simple_IMSI-catcher.py`: bound native UDP listener explicitly to `127.0.0.1:4733` with 4MB socket buffer.
  - Added robust payload length and boundary validation in `extract_imsi_payload` to prevent IndexError and unpacking exceptions on malformed GSMTAP packets.
  - Created automated test suite `tests/test_gsm_pipeline.py`.
* Verification:
  - `pytest tests/test_gsm_pipeline.py`: 4 passed in 0.20s.
  - Synthetic BCCH cell identity decoding verified.
  - UDP loopback packet transmission and reception verified.
  - Overall test suite: 12 passed.

## Phase 5 — API Documentation & Route Normalization (BUG-006)
* Status: PASS
* Actions:
  - Added backward-compatible legacy route aliases in `api.py` (`/status`, `/start`, `/stop`, `/data/imsis`, `/data/bursts`, `/update-codes`, `/health`) mounted before SPA/static fallback to prevent 404/405 errors.
  - Updated `skytracker_onboard/README.md` to document canonical `/api/...` routes alongside legacy aliases.
  - Created automated test suite `tests/test_api.py`.
* Verification:
  - `pytest tests/test_api.py`: canonical and legacy endpoints tested and verified identical behavior.
  - Tested `/status`, `/start`, `/stop`, `/data/imsis`, `/data/bursts`, `/health`.

## Phase 6 — Carrier Code Updater Path & Dependency Repair (BUG-005)
* Status: PASS
* Actions:
  - Fixed `api.py` `update_mcc_codes`: resolved `UPDATE_SCRIPT` absolutely using `os.path.join(os.path.dirname(__file__), "src", "update_codes.py")` and invoked via `PYTHON_PATH` (`sys.executable`).
  - Verified `beautifulsoup4` requirement in virtualenv and added `httpx` for test execution.
  - Tested background task execution via `/api/update-codes` and `/update-codes`.
## Phase 7 — Frontend/Data Contract Synchronization (BUG-004)
* Status: PASS
* Actions:
  - Defined explicit API data contract `format_observation_record` in `api.py` applied across `/api/data/imsis` and `/api/refresh` background cache loop.
  - Normalized SQLite schema columns (`imsioperator`, `imsibrand`) while providing backward-compatible contract aliases (`operator`, `description`).
  - Updated `web_dashboard/script.js` (`renderTable` and `updateMapData`) to safely read `imsioperator || operator` and `imsibrand || description`.
  - Added TMSI fallback tag (`.tmsi-tag` in `style.css`) in the UI when IMSI is not yet demodulated.
  - Aligned table header column labels in `web_dashboard/index.html`.
  - Added automated contract regression test in `tests/test_api.py`.
* Verification:
  - `pytest tests/test_api.py`: 9 passed.
  - Full test suite: 22 passed.

## Phase 8 — Accurate Database Metrics Aggregation (BUG-011)
* Status: PASS
* Actions:
  - Implemented `get_async_aggregate_metrics` in `database.py` to calculate exact database totals (`total_observations`, `unique_imsis`, `unique_tmsis`, `total_bursts`).
  - Integrated server-side metrics into `/api/data/imsis` and `/api/refresh` responses.
  - Updated `web_dashboard/script.js` with `updateMetricsUI` to bind true backend aggregate numbers directly to metric cards without client-side limit clamping.
  - Added third dashboard card for `Unique TMSIs` (`#metric-tmsis`) in `web_dashboard/index.html`.
  - Created scaling test suite `tests/test_metrics.py` testing database scale tiers (0, 1, 49, 50, 51, 500, 5000 records).
* Verification:
  - `pytest tests/test_metrics.py`: 7 passed in 1.26s.
  - Verified limit=50 returns exactly 50 rows while metrics.total_observations reports 51, 500, and 5000 accurately.
  - Full test suite: 29 passed.

## Phase 9 — Dashboard Map Lifecycle & Data Labeling (BUG-003)
* Status: PASS
* Actions:
  - Fixed Leaflet map lifecycle in `web_dashboard/script.js`: lazy-initialized Leaflet container when the modal is opened, avoiding hidden-DOM dimension collapse.
  - Implemented `invalidateSize()` after modal transition (150ms) and added dynamic `resize` window listener to eliminate gray tile distortion.
  - Added observation caching (`cachedImsis`) so markers render immediately upon modal opening even before the next background polling cycle.
  - Relabeled map interface from "Cell Tower Locator" to "RF Observation Locator" with explicit disclaimer notes that coordinates represent hash-approximated observation baselines pending field GPS / OpenCelliD integration.
* Verification:
  - Verified `initMap` idempotency and guarded initialization against multiple invocations.
  - Full test suite: 29 passed.

## Phase 10 — Offline Field Dashboard & Local Asset Bundling (BUG-010)
* Status: PASS
* Actions:
  - Bundled Leaflet 1.9.4 locally in `web_dashboard/vendor/leaflet/` (`leaflet.js`, `leaflet.css`, and marker images in `images/`).
  - Removed remote Google Fonts CDN in `web_dashboard/index.html` and configured responsive native system font stack in `web_dashboard/style.css` to prevent air-gapped render blocking.
  - Updated `web_dashboard/script.js` to explicitly route Leaflet marker icon asset paths to local `/vendor/leaflet/images/` assets.
  - Implemented graceful offline degradation with `#map-offline-banner`: if internet tile requests fail in field deployment, an informative offline banner displays while RF observation markers and subscriber signals remain active.
  - Added automated test in `tests/test_api.py` validating 0 remote CDNs in `index.html` and proper static serving of all vendor assets.
* Verification:
  - `pytest tests/test_api.py`: 10 passed.
  - Full test suite: 30 passed.

## Phase 11 — Startup Script Directory Independence & Process Teardown (BUG-022)
* Status: PASS
* Actions:
  - Rewrote `skytracker_onboard/start.sh` to resolve all paths relative to `SCRIPT_DIR` using `BASH_SOURCE[0]` rather than relying on current working directory.
  - Added robust Python virtual environment resolution (checking `skytracker_onboard/venv`, root `venv`, `.venv`, and system Python fallback).
  - Created root forwarding wrapper `start.sh` so executing `./start.sh` from the repository root works seamlessly.
  - Standardized clean SIGINT/SIGTERM process termination and port/radio hardware cleanup.
  - Added automated test in `tests/test_startup.py` and validated execution from repo root and `skytracker_onboard/`.
* Verification:
  - Tested startup from repository root: API booted, `/api/health` returned 200, clean shutdown completed.
  - Tested startup from `skytracker_onboard/`: API booted, `/api/health` returned 200, clean shutdown completed.
  - `pytest tests/test_startup.py`: 1 passed.
  - Full test suite: 31 passed.

## Phase 12 — Raspberry Pi Deployment Preparation (BUG-008)
* Status: PASS (Static analysis & configuration verified; physical deployment marked UNVERIFIED — Raspberry Pi required)
* Actions:
  - Removed all hardcoded `/home/arun/` paths and `User=arun` from systemd unit files in `skytracker_onboard/systemd/`.
  - Created parameterized template `skytracker-api@.service` utilizing `%I` substitution to support arbitrary usernames.
  - Positioned `skytracker-api` as the primary orchestrator depending on `mosquitto.service`.
  - Removed `WantedBy=multi-user.target` from `skytracker-gsm.service` to prevent boot-time SDR hardware contention on single-SDR setups.
  - Created `skytracker_onboard/systemd/install_systemd.sh` helper to generate clean unit files dynamically for any target user and directory.
  - Created automated test `tests/test_systemd.py`.
* Verification:
  - `pytest tests/test_systemd.py`: 3 passed.
  - Full test suite: 34 passed.
  - Physical boot status remains: `UNVERIFIED — Raspberry Pi required`.

## Phase 13 — Wi-Fi AP Interface Auto-Detection & Parameterization (BUG-012)
* Status: PASS (Static analysis & argument validation verified; physical AP radio & DHCP marked UNVERIFIED — Raspberry Pi required)
* Actions:
  - Updated `skytracker_onboard/setup_ap.sh` to accept an optional wireless interface parameter (`$1`).
  - Added automatic Wi-Fi interface detection via `nmcli` and sysfs network class fallback when no interface is provided.
  - Added explicit validation that the target wireless device actually exists before attempting configuration.
  - Provided clear error diagnostics when no Wi-Fi adapter is present.
  - Created automated test `tests/test_wifi_ap.py`.
* Verification:
  - `pytest tests/test_wifi_ap.py`: 3 passed.
  - Full test suite: 37 passed.
  - Physical AP radio & DHCP status remains: `UNVERIFIED — Raspberry Pi required`.

## Phase 14 — Automated Test Suite Expansion & Real SDR Boundary Separation
* Status: PASS
* Actions:
  - Created `tests/test_mqtt.py` testing telemetry JSON serialization and live loopback pub/sub with Mosquitto.
  - Created `tests/test_hardware_sdr.py` strictly separating:
    - `REAL HARDWARE TEST`: Blog V4 detection, tuner confirmation (R828D), and raw IQ acquisition at 900 MHz.
    - `MOCK TEST`: Software mock validating absence detection when hardware is unplugged.
  - Expanded test coverage across all subsystems: database, API, SDR manager, GSM packet parsing, metrics scaling, startup scripts, systemd units, carrier updater, and Wi-Fi AP.
* Verification:
  - `pytest tests/test_mqtt.py`: 2 passed.
  - `pytest tests/test_hardware_sdr.py`: 3 passed (Real Blog V4 tuned and acquired non-empty IQ samples).
  - Complete automated test suite: 42 passed in 15.88s.

## Phase 15 — Regression Verification Across All Subsystems
* Status: PASS
* Results:
  - 1. Python syntax check: PASS (all modules clean)
  - 2. Import check: PASS (fastapi, scapy, paho-mqtt, gnuradio, gr-gsm, osmosdr, aiosqlite)
  - 3. Unit tests: 42 passed across 11 test suites
  - 4. API startup & health check: PASS
  - 5. Dashboard startup & local vendor assets: PASS (0 external CDN dependencies)
  - 6. Database concurrency & WAL pragma: PASS (0 locking errors)
  - 7. MQTT pub/sub: PASS
  - 8. RTL-SDR Blog V4 real RF acquisition: PASS










