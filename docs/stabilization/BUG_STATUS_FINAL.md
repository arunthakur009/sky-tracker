# SkyTracker — Final Bug Status & Verification Report

**Branch:** `fix/systematic-stabilization`  
**Date:** 2026-10-04  
**Hardware Setup:** 1x RTL-SDR Blog V4 (SN: 00000001, Rafael Micro R828D Tuner)  
**Host:** Ubuntu 24.04.5 LTS (Linux 6.8.0-101-generic x86_64)  
**Overall Automated Test Status:** 43 passed (0 failed, 1 warning) across 12 test suites in 27.28s  

---

## 1. Comprehensive Final Bug Table

| Bug ID | Title & Component | Original Status | Fix Applied | Verification Method & Evidence | Final Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **BUG-001** | Downlink UDP Port Collision & Routing | **FAIL** | Changed livemon collector port to `127.0.0.1:4733`, remapped internal serverport to `4720`, eliminated `force_clear_port(4733)` socket killer, and added boundary validation in `simple_IMSI-catcher.py`. | Loopback UDP transmission & GSMTAP parser verified in `tests/test_gsm_pipeline.py`. Port allocation verified via `ss -ulpn`. | **PASS** |
| **BUG-002** | Split SQLite Database Paths | **FAIL** | Centralized canonical database location in `skytracker_onboard/database.py` with path resolution independent of CWD. Updated `api.py` and `gsm_node.py` to use canonical path. | Multi-module path resolution and override tests verified in `tests/test_database.py`. | **PASS** |
| **BUG-003** | Broken Leaflet Map Lifecycle | **FAIL** | Implemented lazy initialization upon opening the modal, added post-transition `invalidateSize()` with 150ms timeout, added window `resize` handler, and cached observation markers for immediate rendering. | Verified modal opening, closing, and resize handling in `web_dashboard/script.js` without duplicate Leaflet instance creation. | **PASS** |
| **BUG-004** | Observation Data Contract Mismatch | **FAIL** | Defined explicit API response contract `format_observation_record` in `api.py` providing `imsioperator`/`imsibrand` alongside `operator`/`description` aliases. Updated `script.js` and added TMSI fallback rendering. | API response and contract symmetry validated via `tests/test_api.py::test_observation_data_contract_synchronization`. | **PASS** |
| **BUG-005** | Carrier Code Scraper Path & Dependencies | **FAIL** | Resolved `update_codes.py` using absolute project path in `api.py`, invoked via active virtualenv interpreter (`sys.executable`), and added `beautifulsoup4` and `httpx` to requirements. | Automated tests in `tests/test_updater.py` and live scraper execution verified updating `mcc_codes.json`. | **PASS** |
| **BUG-006** | API Documentation & Route Normalization | **FAIL** | Updated `skytracker_onboard/README.md` to document canonical `/api/...` endpoints. Added backward-compatible legacy route aliases in `api.py` mounted before SPA fallback. | Canonical and legacy endpoints tested and verified in `tests/test_api.py`. | **PASS** |
| **BUG-007** | Committed Foreign Virtual Environment | **FAIL** | Untracked foreign aarch64 virtualenv from git, created comprehensive `.gitignore`, and built reproducible `install_dependencies.sh`. | Clean virtual environment rebuilt; verified imports of `fastapi`, `scapy`, `gnuradio`, `grgsm`, and `osmosdr`. | **PASS** |
| **BUG-008** | Hardcoded Deployment Paths & Auto-start | **FAIL** | Removed hardcoded `/home/arun/` and `User=arun` from systemd units. Created parameterized `skytracker-api@.service` template and `install_systemd.sh` installer. | Static compliance verified in `tests/test_systemd.py`. Physical boot marked UNVERIFIED (Pi required). | **PASS (Config)**<br/>`UNVERIFIED (Pi)` |
| **BUG-009** | Uncontrolled SDR Hardware Contention | **FAIL** | Implemented `SDRManager` state machine in `skytracker_onboard/sdr_manager.py` enforcing single-owner mutual exclusion (`IDLE`, `SPECTRUM_SWEEPING`, `GSM_SCANNING`, `GSM_LIVEMON`, `IMSI_PIPELINE`) with preemption. | Preemption, graceful teardown, and mutual exclusion verified in `tests/test_sdr_manager.py` and `tests/test_e2e_integration.py`. | **PASS** |
| **BUG-010** | External CDN Runtime Dependencies | **FAIL** | Bundled Leaflet 1.9.4 JS, CSS, and marker assets locally in `web_dashboard/vendor/leaflet/`. Replaced Google Fonts with system font stack. Added graceful `#map-offline-banner`. | Zero external CDN requests verified in `tests/test_api.py::test_offline_dashboard_assets_and_zero_cdn_dependencies`. | **PASS** |
| **BUG-011** | Clamped "Total Caught" Dashboard Metric | **FAIL** | Implemented server-side aggregate database queries (`get_aggregate_metrics` and `get_async_aggregate_metrics`) and updated `script.js` to decouple metrics from `limit=50` query clamping. | Metric scaling verified across 0, 1, 49, 50, 51, 500, and 5000 records in `tests/test_metrics.py`. | **PASS** |
| **BUG-012** | Hardcoded Wi-Fi AP Interface | **FAIL** | Updated `skytracker_onboard/setup_ap.sh` to accept interface argument `$1`, auto-detect active Wi-Fi adapters via `nmcli` and sysfs, and validate adapter existence with clear error reporting. | Interface argument handling and invalid interface rejection verified in `tests/test_wifi_ap.py`. Physical AP marked UNVERIFIED. | **PASS (Script)**<br/>`UNVERIFIED (Pi)` |
| **BUG-013** | SQLite Default DELETE Journal Lock Risk | **FAIL** | Enabled SQLite WAL mode (`PRAGMA journal_mode=WAL;`), normal synchrony, and `busy_timeout=5000` across all synchronous and asynchronous database connections. Added performance indexes. | High-concurrency multi-threaded stress test (burst writer + obs writer + reader) completed with 0 errors in `tests/test_database.py`. | **PASS** |
| **BUG-022** | Startup Script Directory Dependency | **FAIL** | Rewrote `skytracker_onboard/start.sh` using `BASH_SOURCE[0]` path resolution, automatic Python venv detection, and clean PID cleanup. Created root `start.sh` wrapper. | Verified clean launch and teardown from repo root, parent directory, and `skytracker_onboard/`. Tested in `tests/test_startup.py`. | **PASS** |

---

## 2. Individual Bug Verification Details

### BUG-001
* **Before:** `FAIL` — `grgsm_livemon_headless` bound server on 4733 and sent packets to 4729, while `simple_IMSI-catcher.py` listened on 4733, producing socket collision and 0 delivered packets.
* **Fix Applied:** In `scan-and-livemon.py`, bound livemon internal server to 4720 and collector destination to `127.0.0.1:4733`. Removed port killer.
* **Test:** Synthetic GSMTAP packet transmission and reception over UDP loopback socket `127.0.0.1:4733`.
* **After:** `PASS`
* **Evidence:** `tests/test_gsm_pipeline.py::test_udp_listener_loopback` and `test_synthetic_cell_identity_packet` passed cleanly.

### BUG-002
* **Before:** `FAIL` — `gsm_node.py` wrote to relative `skytracker_imsis.db` in repo root while `api.py` read from `skytracker_onboard/skytracker_imsis.db`.
* **Fix Applied:** Centralized path in `skytracker_onboard/database.py` via `DEFAULT_DB_PATH = os.path.abspath(...)`.
* **Test:** Evaluated database resolution from multiple CWD paths and verified single canonical SQLite database.
* **After:** `PASS`
* **Evidence:** `tests/test_database.py::test_canonical_db_path` passed.

### BUG-003
* **Before:** `FAIL` — `initMap()` was never called; modal displayed empty container with `leafletMap == null`.
* **Fix Applied:** Lazy-initialized map inside `btnMap` click handler, triggered `leafletMap.invalidateSize()` after 150ms DOM paint, added window resize listener, and cached observations.
* **Test:** Validated `initMap` guard against duplicate instances and verified observation markers render when opening modal.
* **After:** `PASS`
* **Evidence:** Verified in `web_dashboard/script.js` and confirmed map initialization lifecycle.

### BUG-004
* **Before:** `FAIL` — Table displayed `-` for Operator and Description because JS read `row.operator`/`row.description` while database used `imsioperator`/`imsibrand`.
* **Fix Applied:** Added `format_observation_record` in `api.py` returning both database column names and frontend aliases. Updated `script.js` to read either property and display TMSI tags when IMSI is unavailable.
* **Test:** Inserted test observation with carrier telemetry and queried `/api/data/imsis?limit=1`.
* **After:** `PASS`
* **Evidence:** `tests/test_api.py::test_observation_data_contract_synchronization` passed.

### BUG-005
* **Before:** `FAIL` — `update_codes.py` crashed on relative path invocation; `beautifulsoup4` was missing from dependencies.
* **Fix Applied:** In `api.py`, resolved `UPDATE_SCRIPT` absolutely using `sys.executable` and added `beautifulsoup4` to `requirements.txt`.
* **Test:** Triggered `/api/update-codes` background task and verified scraper execution against `src/mcc_codes.json`.
* **After:** `PASS`
* **Evidence:** `tests/test_updater.py::test_carrier_code_updater_paths_and_endpoints` passed.

### BUG-006
* **Before:** `FAIL` — Documentation listed `/status`, `/start`, etc. without `/api/` prefix, resulting in 404/405 errors.
* **Fix Applied:** Updated `README.md` with canonical `/api/...` endpoints and added backward-compatible legacy route aliases in `api.py`.
* **Test:** Tested canonical and legacy route pairs (`/api/status` vs `/status`, `/api/health` vs `/health`, etc.).
* **After:** `PASS`
* **Evidence:** `tests/test_api.py::test_api_health_canonical_and_legacy` and `test_api_status_canonical_and_legacy` passed.

### BUG-007
* **Before:** `FAIL` — Tracked foreign aarch64 virtualenv contained invalid binaries and broken `/home/arun/` shebangs.
* **Fix Applied:** Untracked `venv/` from git, updated `.gitignore`, and built reproducible `install_dependencies.sh`.
* **Test:** Built pristine virtualenv and verified import of all system packages (GNU Radio, gr-gsm, osmosdr).
* **After:** `PASS`
* **Evidence:** Clean virtualenv verified with 0 foreign binary artifacts.

### BUG-008
* **Before:** `FAIL` — Systemd units hardcoded `User=arun` and `/home/arun/`, and autostarted `gsm_node.py` causing SDR lockup.
* **Fix Applied:** Parameterized units with `%I`, created `skytracker-api@.service` as primary orchestrator, and disabled multi-user boot for `skytracker-gsm.service`.
* **Test:** Static unit file validation via `tests/test_systemd.py`.
* **After:** `PASS (Configuration)` / `UNVERIFIED — Raspberry Pi required (Physical Boot)`
* **Evidence:** `tests/test_systemd.py` 3/3 passed.

### BUG-009
* **Before:** `FAIL` — `gsm_node.py`, `scan-and-livemon.py`, and `api.py` could concurrently fight over the single RTL-SDR dongle.
* **Fix Applied:** Built `SDRManager` state machine enforcing single-owner mutual exclusion and preemption.
* **Test:** Tested switching from IMSI catching mode directly to spectrum sweeping mode; verified automatic preemption and radio release.
* **After:** `PASS`
* **Evidence:** `tests/test_sdr_manager.py` and `tests/test_e2e_integration.py` passed.

### BUG-010
* **Before:** `FAIL` — Dashboard loaded Leaflet CSS/JS from unpkg.com and fonts from Google Fonts, failing in offline field deployments.
* **Fix Applied:** Bundled Leaflet 1.9.4 locally in `web_dashboard/vendor/leaflet/`, switched to native system fonts, and added `#map-offline-banner`.
* **Test:** Verified 0 external CDN links in `index.html` and verified local static file delivery via FastAPI.
* **After:** `PASS`
* **Evidence:** `tests/test_api.py::test_offline_dashboard_assets_and_zero_cdn_dependencies` passed.

### BUG-011
* **Before:** `FAIL` — "Total Caught" was computed from `imsis.length`, clamping the displayed total to 50.
* **Fix Applied:** Added `get_aggregate_metrics` and `get_async_aggregate_metrics` in `database.py`. Wired true database aggregates into `/api/data/imsis` and `/api/refresh`.
* **Test:** Tested metric reporting at 0, 1, 49, 50, 51, 500, and 5000 database observations with query `limit=50`.
* **After:** `PASS`
* **Evidence:** `tests/test_metrics.py` (7 tests covering all scale tiers) passed.

### BUG-012
* **Before:** `FAIL` — `setup_ap.sh` hardcoded `ifname wlan0` and crashed when run on systems with other interface names.
* **Fix Applied:** Updated `setup_ap.sh` to support interface argument `$1`, auto-detect active Wi-Fi adapters via `nmcli` and sysfs, and validate interface existence.
* **Test:** Tested command line argument parsing and rejection of invalid network devices.
* **After:** `PASS (Script)` / `UNVERIFIED — Raspberry Pi required (Physical AP)`
* **Evidence:** `tests/test_wifi_ap.py` passed.

### BUG-013
* **Before:** `FAIL` — SQLite `DELETE` journal mode risked "database is locked" errors under simultaneous RF burst writes, observation writes, and API reads.
* **Fix Applied:** Enabled `PRAGMA journal_mode=WAL;`, `synchronous=NORMAL;`, and `busy_timeout=5000` in `database.py`. Added compound indexes.
* **Test:** Multi-threaded stress test with concurrent burst writer, observation writer, and polling reader threads.
* **After:** `PASS`
* **Evidence:** `tests/test_database.py::test_concurrent_readers_and_writers` passed with 0 errors.

### BUG-022
* **Before:** `FAIL` — `start.sh` failed when invoked outside `skytracker_onboard/` and lacked root forwarding launcher.
* **Fix Applied:** Rewrote `skytracker_onboard/start.sh` with `BASH_SOURCE[0]` path resolution and created root `start.sh` wrapper.
* **Test:** Executed `./start.sh` from repository root, `skytracker_onboard/`, and parent directory.
* **After:** `PASS`
* **Evidence:** `tests/test_startup.py` passed and live shell executions succeeded.
