# SkyTracker — Post-Stabilization Audit, Integrity Check & Next-Phase Readiness

**Audit Date:** 2026-10-04  
**Auditor:** Agentic Software Engineer (Stabilization & Quality Lead)  
**Host Environment:** Ubuntu 24.04.5 LTS (x86_64, Linux 6.8.0-101-generic)  
**Active Hardware:** 1x RTL-SDR Blog V4 (Generic RTL2832U OEM, Rafael Micro R828D Tuner, SN: `00000001`)  
**Unavailable Hardware:** Raspberry Pi (Physical Single-Board Computer)  
**Target Repository:** `/home/arunthakur/sky-tracker`  
**Git Branch:** `fix/systematic-stabilization`  
**Git Commit (HEAD):** `bdbe2e0fc0fb518c03791d44c77b7c64e4e1dc1a` (`bdbe2e0`)  

---

## 1. Executive Summary

This independent post-stabilization audit evaluates the stability, reproducibility, internal consistency, and hardware readiness of the SkyTracker repository following the systematic resolution of BUG-001 through BUG-013 and BUG-022.

The stabilization claims made in prior reports were audited through static code inspection, dynamic API verification, multi-directory execution testing, and physical RF testing on the connected RTL-SDR Blog V4 hardware.

### Key Conclusions:
1. **Core Stabilization Verified:** All 14 reported defects (BUG-001 through BUG-013, and BUG-022) are confirmed resolved and verified. Single-SDR arbitration, SQLite WAL concurrency, API route normalization, local asset bundling, and CWD independence are fully operational.
2. **Automated Test Suite Verified:** The test suite contains exactly **43 collected tests**, and **43 passed** in 26.79 seconds with 0 failures and 1 deprecation warning.
3. **Physical Hardware Verified:** The RTL-SDR Blog V4 was detected, successfully tuned to 900 MHz, and acquired 400 KB of raw IQ samples with zero dropped buffers.
4. **Hardware Boundaries Preserved:** Raspberry Pi-specific physical integrations (Wi-Fi AP broadcasting, client DHCP leases, systemd cold boot, thermal stability, 5V USB power delivery) remain strictly classified as `UNVERIFIED — Raspberry Pi required`.
5. **New Issues Identified:** A second-pass audit identified 4 new defects (**BUG-101 through BUG-104**) and 3 documentation inconsistencies (**DOC-001 through DOC-003**), which are documented with root causes and reproduction steps.

---

## 2. Actual Git State & Repository Hygiene

### Git Reference Baseline
```bash
$ git status
On branch fix/systematic-stabilization
nothing to commit, working tree clean

$ git rev-parse HEAD
bdbe2e0fc0fb518c03791d44c77b7c64e4e1dc1a

$ git log --oneline -5
bdbe2e0 docs(stabilization): finalize audit baseline, bug status matrix, regression report, and Pi hardware checklist (Phase 17)
c73ef91 test(e2e): verify single-SDR lifecycle, preemption, and process arbitrament (Phase 16)
ffde754 test: expand automated test coverage and separate real SDR hardware boundaries (Phase 14 & 15)
f292036 fix(wifi): auto-detect wireless interfaces and support argument override (BUG-012)
26515ce fix(deploy): parameterize systemd units and prevent SDR contention at boot (BUG-008)
```

### Tracked File & Cleanliness Audit
An exhaustive inspection of all 55 tracked files confirmed:
- **No tracked virtual environments:** `skytracker_onboard/venv/` was completely removed in commit `970757c` and is ignored in `.gitignore`.
- **No tracked database files:** Zero `.db`, `.sqlite`, `.db-wal`, or `.db-shm` files exist in git tracking.
- **No tracked log files:** `logs/*.log`, `logs/*.jsonl`, and root `gsm_log.txt` are excluded.
- **No leaked credentials or tokens:** Scans for API keys, secret keys, passwords, and `.env` files returned zero leaks. The only password is the documented default AP PSK (`rescueadmin`) in `setup_ap.sh`.
- **No foreign architecture binaries:** Zero `.so`, `.o`, `.pyc`, or aarch64 binaries exist in the working tree.
- **Working Tree Cleanliness:** `git status --short` returns completely clean.

---

## 3. Stabilization Report Verification Table

Every defect claimed resolved in `BUG_STATUS_FINAL.md` and `FINAL_STABILIZATION_REPORT.md` was cross-checked against actual code in the repository:

| Bug ID | Title | Reported Status | Repository Code Location | Verified In Repo | Test Evidence | Actual Status |
| :--- | :--- | :---: | :--- | :---: | :--- | :---: |
| **BUG-001** | UDP Port Collision & Routing | **PASS** | `scan-and-livemon.py:117,142` (`collectorport=4733`, `serverport=4720`)<br/>`simple_IMSI-catcher.py:337,353` (binds `4733`) | **YES** | `tests/test_gsm_pipeline.py::test_udp_listener_loopback` passed | **PASS** |
| **BUG-002** | Split SQLite DB Paths | **PASS** | `database.py:19-25` (`DEFAULT_DB_PATH`)<br/>`api.py:58`, `gsm_node.py:39`, `simple_IMSI-catcher.py:127` | **YES** | Multi-CWD test from `/`, `/tmp`, repo root resolved identical path | **PASS** |
| **BUG-003** | Broken Leaflet Map Lifecycle | **PASS** | `web_dashboard/script.js:120-149` (lazy-init in `btnMap` click, `invalidateSize()`, resize handler) | **YES** | Modal opens cleanly, resize listener attached, zero duplicate Leaflet maps | **PASS** |
| **BUG-004** | Observation Contract Mismatch | **PASS** | `api.py:80-98` (`format_observation_record`)<br/>`web_dashboard/script.js:280-282` (TMSI tag fallback) | **YES** | `tests/test_api.py::test_observation_data_contract_synchronization` passed | **PASS** |
| **BUG-005** | Carrier Code Scraper Paths | **PASS** | `api.py:60,234-245` (absolute `UPDATE_SCRIPT`, active `sys.executable`) | **YES** | `tests/test_updater.py::test_carrier_code_updater_paths_and_endpoints` passed | **PASS** |
| **BUG-006** | API Docs & Route Mismatch | **PASS** | `api.py:147-279` (canonical `/api/` routes)<br/>`api.py:298-325` (legacy aliases)<br/>`skytracker_onboard/README.md:30-58` | **YES** | `tests/test_api.py::test_api_status_canonical_and_legacy` passed | **PASS** |
| **BUG-007** | Committed Foreign Virtualenv | **PASS** | `.gitignore:1-5`, `install_dependencies.sh` | **YES** | Venv recreated from scratch with `--system-site-packages`; all imports pass | **PASS** |
| **BUG-008** | Hardcoded Deployment Paths | **PASS** | `systemd/skytracker-api@.service:20-24` (`%I` parameters)<br/>`skytracker-gsm.service:25` (`WantedBy` omitted) | **YES** | `tests/test_systemd.py` passed (Static config valid; physical Pi boot unverified) | **PASS (Config)**<br/>`UNVERIFIED (Pi)` |
| **BUG-009** | SDR Hardware Contention | **PASS** | `sdr_manager.py:22-29,78-215` (`SDRMode`, preemption, `start_new_session=True`, PGID kill) | **YES** | `tests/test_sdr_manager.py` and `tests/test_e2e_integration.py` passed | **PASS** |
| **BUG-010** | External CDN Dependencies | **PASS** | `web_dashboard/index.html:8-10` (local `/vendor/leaflet/`)<br/>`web_dashboard/style.css` (native system fonts)<br/>`web_dashboard/script.js:410-417` (`#map-offline-banner`) | **YES** | `tests/test_api.py::test_offline_dashboard_assets_and_zero_cdn_dependencies` passed | **PASS** |
| **BUG-011** | Clamped Dashboard Metric | **PASS** | `database.py:109-160` (`get_aggregate_metrics`, `get_async_aggregate_metrics`)<br/>`web_dashboard/script.js:234-255` | **YES** | `tests/test_metrics.py` (scaling verified across 0, 1, 49, 50, 51, 500, 5000 rows) | **PASS** |
| **BUG-012** | Hardcoded Wi-Fi AP Interface | **PASS** | `setup_ap.sh:33-65` (`WLAN_IF="${1:-}"`, `nmcli` / sysfs auto-detect, validation check) | **YES** | `tests/test_wifi_ap.py` passed (Script logic valid; physical AP unverified) | **PASS (Script)**<br/>`UNVERIFIED (Pi)` |
| **BUG-013** | SQLite Concurrency & Locking | **PASS** | `database.py:30-32,55-57` (`PRAGMA journal_mode=WAL;`, `busy_timeout=5000;`) | **YES** | `tests/test_database.py::test_concurrent_readers_and_writers` (multi-threaded load, 0 errors) | **PASS** |
| **BUG-022** | Startup Script Directory Dep. | **PASS** | `start.sh:6` and `skytracker_onboard/start.sh:6-7` (`BASH_SOURCE[0]`, `REPO_ROOT`) | **YES** | `tests/test_startup.py` passed; executed from `/`, parent, and onboard directory | **PASS** |

---

## 4. Test Results Audit

The automated test suite was executed via `./skytracker_onboard/venv/bin/python3 -m pytest -q` and `pytest --collect-only -q`.

### Test Summary Metrics:
- **Total Tests Collected:** 43
- **Total Tests Passed:** 43 (100% pass rate)
- **Total Tests Failed:** 0
- **Warnings:** 1 (`StarletteDeprecationWarning` regarding `httpx` in Starlette `TestClient`)
- **Execution Time:** 26.79 seconds

### Test Breakdown by Subsystem & Dependency:
| Category | Suite File | Tests | Dependencies Required |
| :--- | :--- | :---: | :--- |
| **API Endpoints & Contracts** | `tests/test_api.py` | 10 | FastAPI, TestClient, aiosqlite |
| **Database Concurrency & WAL** | `tests/test_database.py` | 5 | SQLite3, aiosqlite |
| **End-to-End Mode Switching** | `tests/test_e2e_integration.py` | 1 | FastAPI, SDRManager, SQLite |
| **GSM Downlink Pipeline** | `tests/test_gsm_pipeline.py` | 4 | Scapy, gr-gsm (parsers) |
| **Physical SDR Hardware** | `tests/test_hardware_sdr.py` | 3 | **Real RTL-SDR Blog V4 hardware** (2 real tests, 1 mock) |
| **Database Metrics Scaling** | `tests/test_metrics.py` | 7 | SQLite3 (parameterized 0 to 5000 rows) |
| **MQTT Telemetry Pub/Sub** | `tests/test_mqtt.py` | 2 | **Local Mosquitto broker** (`127.0.0.1:1883`) |
| **SDR Resource Arbitration** | `tests/test_sdr_manager.py` | 3 | Subprocess, signals, asyncio |
| **Startup Orchestration** | `tests/test_startup.py` | 1 | Bash, file permissions |
| **Systemd Service Templates** | `tests/test_systemd.py` | 3 | Static file parsing |
| **Carrier Code Updater** | `tests/test_updater.py` | 1 | Subprocess, sys.executable |
| **Wi-Fi AP Script Logic** | `tests/test_wifi_ap.py` | 3 | Bash, sysfs mocks |

---

## 5. Hardware Verification Audit

### Physical Device Confirmation
```text
$ lsusb | grep -i rtl
Bus 003 Device 019: ID 0bda:2838 Realtek Semiconductor Corp. RTL2838 DVB-T

$ rtl_test -t
Found 1 device(s):
  0:  RTLSDRBlog, Blog V4, SN: 00000001
Using device 0: Generic RTL2832U OEM
Found Rafael Micro R828D tuner
RTL-SDR Blog V4 Detected
Sampling at 2048000 S/s.
```

### Real IQ Acquisition Verification
Controlled raw IQ acquisition was conducted using `rtl_sdr`:
```bash
rtl_sdr -f 900000000 -s 2048000 -n 204800 /tmp/test_iq.raw
```
- **Center Frequency:** 900.0 MHz (GSM uplink band)
- **Sample Rate:** 2.048 MS/s
- **Output:** 400 KB uncompressed IQ file generated with 0 sample drops or USB timeouts.
- Osmocom GNU Radio block (`osmosdr.source("rtl")`) was verified to detect and tune the Blog V4 successfully.

### Process Isolation & Cleanup Verification
`ps aux | grep -E 'rtl_power|grgsm|gsm_node|livemon|rtl_test'` was run before and after execution:
- Zero zombie or orphan SDR processes remained.
- SDRManager successfully acquired and released device access without leaving stale USB locks.

---

## 6. Database Integrity Audit

1. **Single Canonical Path:** Centralized in `skytracker_onboard/database.py` via:
   ```python
   DEFAULT_DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "skytracker_imsis.db"))
   ```
2. **CWD Independence:** Path resolution was verified from `/`, `/home/arunthakur/sky-tracker`, `/home/arunthakur/sky-tracker/skytracker_onboard`, and `/tmp`. All resolve identically to `/home/arunthakur/sky-tracker/skytracker_onboard/skytracker_imsis.db`.
3. **Environment Override:** `SKYTRACKER_DB_PATH` is checked by `get_db_path()`, enabling isolated database fixtures during testing without polluting production databases.
4. **WAL Mode & Pragmas:** Both `get_connection()` (sync) and `get_async_connection()` (async) execute:
   - `PRAGMA journal_mode=WAL;`
   - `PRAGMA synchronous=NORMAL;`
   - `PRAGMA busy_timeout=5000;`
5. **Indexes:** Compound indexes exist and are created idempotently in `init_db()`:
   - `idx_observations_stamp` ON `observations(stamp DESC)`
   - `idx_observations_imsi` ON `observations(imsi)`
   - `idx_observations_tmsi1` ON `observations(tmsi1)`
   - `idx_rf_bursts_timestamp` ON `rf_bursts(timestamp DESC)`
6. **Aggregate Helpers:** `get_aggregate_metrics()` and `get_async_aggregate_metrics()` perform direct SQL aggregate queries (`SELECT COUNT(*)`, `SELECT COUNT(DISTINCT imsi)`), eliminating UI metric clamping.
7. **Zero Root Database Pollution:** Confirmed that running modules from any directory creates zero databases in the root or current working directory.

---

## 7. SDR Resource Manager Audit

1. **State Machine Integrity:**
   - Valid states: `IDLE`, `SPECTRUM_SWEEPING`, `GSM_SCANNING`, `GSM_LIVEMON`, `IMSI_PIPELINE`, `STOPPING`.
   - Transitions strictly enforce mutual exclusion over the single RTL-SDR Blog V4.
2. **Process Group Management:**
   - `subprocess.Popen` is called with `start_new_session=True` for all sub-processes (`gsm_node`, `scan_livemon`, `imsi_catcher`).
   - Termination uses `os.killpg(os.getpgid(proc.pid), signal.SIGTERM)` to kill all spawned child processes (including `grgsm_livemon_headless`).
3. **Graceful & Forceful Escalation:**
   - Evaluates process status over 3.0 seconds (6 checks at 0.5s intervals).
   - If processes remain alive after 3.0 seconds, escalates to `os.killpg(..., signal.SIGKILL)`.
   - Invokes `reset_sdr.sh` and applies a 1.0s hardware bus settling delay before returning to `IDLE`.
4. **Preemption Logic:**
   - Requesting `start_spectrum_node()` while in `IMSI_PIPELINE` automatically stops the IMSI catcher and scanner before launching the spectrum node.
   - Requesting `start_imsi_pipeline()` while in `SPECTRUM_SWEEPING` automatically stops the spectrum node before launching the IMSI pipeline.
5. **Race Condition Finding:**
   - A non-atomic lock release during preemption was discovered (documented below as BUG-103).

---

## 8. GSM Pipeline Integrity Audit

1. **UDP Port Architecture (BUG-001 Verification):**
   ```text
   grgsm_livemon_headless
     --serverport=4720        (internal loopback server)
     --collectorport=4733     (emits GSMTAP UDP frames)
              │
              │ UDP Loopback (127.0.0.1:4733)
              ▼
   simple_IMSI-catcher.py
     binds: 127.0.0.1:4733    (SO_RCVBUF=4MB)
   ```
   - `serverport` (4720) and `collectorport` (4733) are cleanly decoupled.
   - `simple_IMSI-catcher.py` receives decoded packets directly without socket collision.
2. **GSMTAP Parsing & Malformed Packet Safety:**
   - `extract_imsi_payload()` enforces a minimum byte length check (`len(pkt) < 0x20` drops cleanly).
   - CCCH / Paging request parsers defensively check bounds (`len(b_array) > 0x1E`, etc.) before indexing slices.
   - Cell ID extraction handles malformed or truncated BCCH packets without raising unhandled exceptions.
3. **Data Flow to Storage:**
   - `simple_IMSI-catcher.py` dynamically imports `database.py` and uses canonical `init_db()` and `get_connection()` for SQLite persistence.

---

## 9. API Audit & Route Table

FastAPI routes registered in `skytracker_onboard/api.py`:

| Endpoint | Method | Purpose | Response Type | Verified In Test Suite |
| :--- | :---: | :--- | :--- | :---: |
| `/api/status` | `GET` | Return SDR state machine and process statuses | JSON (`mode`, `sdr_locked`, `status`) | `test_api.py` |
| `/api/start/imsi` | `POST` | Launch IMSI catching pipeline | JSON (`message`, `mode`) | `test_e2e_integration.py` |
| `/api/start/node` | `POST` | Launch GSM spectrum sweeping node | JSON (`message`, `mode`) | `test_e2e_integration.py` |
| `/api/start` | `POST` | Default start route (delegates to IMSI pipeline) | JSON (`message`, `mode`) | `test_api.py` |
| `/api/stop` | `POST` | Terminate all active SDR tracking processes | JSON (`message`) | `test_api.py` |
| `/api/data/imsis` | `GET` | Fetch latest observations with aggregate metrics | JSON (`imsis`, `metrics`) | `test_api.py` |
| `/api/data/bursts` | `GET` | Fetch latest RF energy bursts | JSON (`bursts`) | `test_api.py` |
| `/api/refresh` | `GET` | Background-cached telemetry snapshot | JSON (`status`, `mode`, `imsis`, `bursts`, `metrics`) | `test_api.py` |
| `/api/update-codes` | `POST` | Trigger asynchronous MCC/MNC Wikipedia scraper | JSON (`message`) | `test_updater.py` |
| `/api/logs` | `GET` | Tail last N lines across SDR process logs | JSON (`logs`) | `test_api.py` |
| `/api/debug` | `GET` | Confirm API handling and dashboard mount path | JSON (`status`, `prefix`, `mount_point`) | `test_api.py` |
| `/api/health` | `GET` | Liveness health check | JSON (`status`, `api`) | `test_api.py` |
| `/api/ping` | `GET` | Simple connectivity check | JSON (`ping`) | `test_api.py` |
| `/favicon.ico` | `GET` | Inline SVG radar icon | `image/svg+xml` | `test_api.py` |
| `/status` | `GET` | Legacy alias for `/api/status` | JSON | `test_api.py` |
| `/start` | `POST` | Legacy alias for `/api/start` | JSON | `test_api.py` |
| `/stop` | `POST` | Legacy alias for `/api/stop` | JSON | `test_api.py` |
| `/data/imsis` | `GET` | Legacy alias for `/api/data/imsis` | JSON | `test_api.py` |
| `/data/bursts` | `GET` | Legacy alias for `/api/data/bursts` | JSON | `test_api.py` |
| `/update-codes` | `POST` | Legacy alias for `/api/update-codes` | JSON | `test_api.py` |
| `/health` | `GET` | Legacy alias for `/api/health` | JSON | `test_api.py` |
| `/` | `GET` | Serve `web_dashboard/index.html` | `text/html` | Browser / TestClient |
| `/{path:path}` | `GET` | Serve static assets (`script.js`, `style.css`, Leaflet vendor files) | Static file | Browser / TestClient |

**Route Mounting Precedence:** The catch-all `/{path:path}` static route is mounted at the very end of `api.py` and contains an explicit check (`if path.startswith("api/"): raise HTTPException(status_code=404)`) preventing any shadow masking of API endpoints.

---

## 10. Frontend Contract Audit

Comparison of `web_dashboard/script.js` against `skytracker_onboard/api.py`:

| Field | Source Table / API | Frontend Mapping | Contract Alignment | Notes |
| :--- | :--- | :--- | :---: | :--- |
| `stamp` | `observations.stamp` | `formatDate(row.stamp)` | **ALIGNED** | Formatted via `Date.toLocaleTimeString()` with fallback |
| `imsi` | `observations.imsi` | `row.imsi` | **ALIGNED** | Displayed in Subscriber ID column |
| `tmsi1` | `observations.tmsi1` | `row.tmsi1` | **ALIGNED** | Fallback when IMSI is null (`<span class="tmsi-tag">TMSI: ...</span>`) |
| `mcc` | `observations.mcc` | `escapeHTML(row.mcc)` | **ALIGNED** | Rendered with '-' fallback |
| `mnc` | `observations.mnc` | `escapeHTML(row.mnc)` | **ALIGNED** | Rendered with '-' fallback |
| `operator` | `imsioperator` / `operator` | `row.imsioperator \|\| row.operator` | **ALIGNED** | Dual-aliased in `format_observation_record` (BUG-004 fix) |
| `description` | `imsibrand` / `description` | `row.imsibrand \|\| row.description` | **ALIGNED** | Dual-aliased in `format_observation_record` (BUG-004 fix) |
| `cell` | `observations.cell` | `row.cell` | **ALIGNED** | Used in map marker grouping and coordinate hashing |
| `lac` | `observations.lac` | `row.lac` | **ALIGNED** | Used in map marker popup content |
| `total_observations` | `metrics.total_observations` | `metric-total` card | **ALIGNED** | True database count; decoupled from `LIMIT 50` query |
| `unique_imsis` | `metrics.unique_imsis` | `metric-unique` card | **ALIGNED** | True database count |
| `unique_tmsis` | `metrics.unique_tmsis` | `metric-tmsis` card | **ALIGNED** | True database count |
| `rf_bursts.timestamp`| `rf_bursts.timestamp` | `burst.timestamp` | **ALIGNED** | Rendered in activity feed |
| `rf_bursts.frequency`| `rf_bursts.frequency` | `burst.frequency` | **ALIGNED** | Rendered as `Signal Burst @ {freq} MHz` |
| `rf_bursts.rssi` | `rf_bursts.rssi` | `burst.rssi` | **ALIGNED** | Rendered as `{rssi} dBm` |

---

## 11. Offline Dashboard Audit

### Runtime Asset Inventory
- `index.html`:
  - Stylesheet: `<link rel="stylesheet" href="/vendor/leaflet/leaflet.css">` (**LOCAL**)
  - Stylesheet: `<link rel="stylesheet" href="/style.css">` (**LOCAL**)
  - Script: `<script src="/vendor/leaflet/leaflet.js" defer></script>` (**LOCAL**)
  - Favicon: `<link rel="icon" type="image/svg+xml" href="/favicon.ico">` (**LOCAL INLINE**)
- Typography: `web_dashboard/style.css` uses native system fonts:
  `-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif`.
  Zero requests to Google Fonts.

### Map Tile Boundary vs Offline Behavior:
- **Software Offline Support:** 100% functional. Leaflet 1.9.4, markers, styles, table rendering, telemetry polling, and metric calculations run completely offline.
- **Geographic Base Map Tiles:** The only external HTTP request in the entire frontend is CartoDB's dark basemap:
  `https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png`.
- **Degradation Handling:** If map tiles fail to load (as occurs in field operations without cellular/satellite backhaul), `tileLayer.on('tileerror')` triggers `#map-offline-banner`:
  > ⚠️ Field Mode (Offline): Map tiles unavailable without internet. RF observation coordinates and subscriber markers remain active.
- Observation markers, cell IDs, detected subscriber lists, and popups remain fully interactive on the coordinate canvas even when base tiles are unavailable.

---

## 12. Startup & Systemd Deployment Audit

1. **Startup Scripts:**
   - Root `start.sh` dynamically resolves directory via `SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"` and executes `skytracker_onboard/start.sh`.
   - `skytracker_onboard/start.sh` resolves python interpreter from venv, sets `PYTHONUNBUFFERED=1`, handles `SIGINT`/`SIGTERM` via `trap cleanup`, checks health before starting browser, and tails `scan_livemon.log`.
   - Permissions: Both `start.sh` scripts have executable mode (`rwxrwxr-x`).
2. **Systemd Templates:**
   - `skytracker-api@.service` utilizes `%I` for user parameterization (`User=%I`, `WorkingDirectory=/home/%I/sky-tracker/skytracker_onboard`).
   - Unit order: `After=network.target mosquitto.service`, `Wants=mosquitto.service`.
   - `skytracker-gsm.service`: Intentionally omits `WantedBy=multi-user.target` to prevent auto-starting the standalone spectrum sweeper at boot, ensuring the RTL-SDR is free for the API and `SDRManager`.
   - `install_systemd.sh`: Parameterized installer script that configures `skytracker-api.service` tailored to the active user and installation directory.
   - **Status:** Static systemd configurations are valid and tested. Cold boot execution remains `UNVERIFIED — Raspberry Pi required`.

---

## 13. Dependency Reproducibility Audit

### System (APT) vs Python (PIP) Dependencies
SkyTracker requires a hybrid dependency model because GNU Radio and `gr-gsm` provide native C++ compiled extensions that cannot be installed via pip.

1. **System Packages (APT):**
   ```bash
   sudo apt install -y rtl-sdr gr-gsm mosquitto librtlsdr-dev python3-venv python3-pip
   ```
2. **Python Environment Setup:**
   `install_dependencies.sh` configures the virtual environment using:
   ```bash
   python3 -m venv --system-site-packages skytracker_onboard/venv
   ```
   The `--system-site-packages` flag is mandatory so the venv can access `gnuradio`, `gnuradio.gsm`, and `osmosdr` system packages while maintaining isolated pip packages.
3. **Pip Requirements (`requirements.txt`):**
   - `paho-mqtt>=2.0.0`
   - `fastapi`
   - `uvicorn`
   - `aiosqlite`
   - `scapy`
   - `beautifulsoup4`
   - `pytest`
   - `httpx`
   - `setuptools`
4. **Reproducibility Test:** Successfully verified by executing `./install_dependencies.sh` in a pristine directory. All imports passed.

---

## 14. Security & Configuration Sanity Check

1. **Hardcoded Credentials:**
   - No secret keys, API tokens, or private certificates exist in the repository.
   - The default Wi-Fi AP PSK in `setup_ap.sh` is `rescueadmin`. This is acceptable for a field emergency deployment tool but should be operator-configurable.
2. **Subprocess Invocations & Shell Injection:**
   - In `scan-and-livemon.py` line 107: `subprocess.run(cmd, shell=True)` is used in `force_clear_port(port)`. While `port` is internally hardcoded to 4720, invoking `shell=True` with `lsof | xargs kill -9` is an insecure pattern (documented as BUG-101).
   - In `sdr_manager.py`: All subprocesses are launched via tokenized argument lists (`cmd = [self.python_bin, ...]`) with `shell=False`.
3. **CORS Policy:**
   - `CORSMiddleware` in `api.py` configures `allow_origins=["*"]`. This is appropriate for a headless embedded node accessed over Wi-Fi AP, but should be documented as open.
4. **File Permissions:**
   - All source files have standard `644` / `755` permissions; zero world-writable (`777`) files exist.

---

## 15. Code Quality & Technical Debt Audit

1. **Dead Code:**
   - `wiki.html` at the repository root is an unreferenced 100 KB static Wikipedia HTML page from early testing. It should be removed from git tracking.
   - `simple_IMSI-catcher.py` lines 137-147 contains legacy MySQL database connection logic requiring `MySQLdb` and `decouple` (which are not in `requirements.txt`). This code path is unreachable unless `-z` is explicitly passed.
   - `immediate_assignment_catcher.py` is an orphaned diagnostic utility not integrated into `sdr_manager` or `api.py`.
2. **Comment Discrepancies:**
   - In `script.js` line 19, a comment claims: `// Start Heartbeat polling every 10 seconds to save CPU/Heat`. However, line 24 sets the interval to `30000` (30 seconds).

---

## 16. New Bugs Discovered (BUG-101 through BUG-104)

During this second-pass audit, 4 new defects were discovered:

### BUG-101
* **Component:** `skytracker_onboard/src/scan-and-livemon.py` (lines 102-110)
* **Severity:** MEDIUM
* **Observed Behavior:** `force_clear_port(port)` executes `cmd = f"lsof -t -i:{port} | xargs kill -9"` via `subprocess.run(..., shell=True)`.
* **Expected Behavior:** Port clearing should use native Python socket inspection or `fuser` / `ss` with defensive argument checks, without relying on `shell=True` or assuming `lsof` is installed.
* **Root Cause:** Reliance on `lsof` which is not installed by default on minimal Raspberry Pi OS Lite, combined with unhandled empty `xargs` execution.
* **Reproduction:** Run `scan-and-livemon.py` on a minimal Debian installation without `lsof`.
* **Impact:** Port cleanup fails silently; unhandled error logged if `xargs kill` receives no arguments.
* **Recommended Fix:** Replace with `subprocess.run(["fuser", "-k", f"{port}/tcp"], capture_output=True)` or native socket binding error handling.
* **Test Required:** Verify port clearing function on a system lacking `lsof`.

### BUG-102
* **Component:** `skytracker_onboard/src/scan-and-livemon.py` (lines 129-153)
* **Severity:** HIGH
* **Observed Behavior:** When `--rotate` is false and `opts.numreceivers > 1` (or default multiple stations found), a `for freq in freqs_to_monitor:` loop launches multiple `grgsm_livemon_headless` processes simultaneously, each with `--args=rtl=0`.
* **Expected Behavior:** On a single-SDR system, the scanner must never launch multiple concurrent `grgsm_livemon_headless` processes.
* **Root Cause:** Legacy multi-receiver loop from an earlier multi-SDR prototype was not clamped to `max_receivers=1`.
* **Reproduction:** Run `python3 src/scan-and-livemon.py -n 2` on a system with 1 RTL-SDR.
* **Impact:** Immediate USB device contention (`[Errno 16] Resource busy`), corrupting IQ acquisition.
* **Recommended Fix:** Clamp `numreceivers` to `1` when only one SDR is present, or mandate `-r` (hopping mode) whenever multiple frequencies are selected.
* **Test Required:** Verify that `execute_monitor_workflow(opts)` never spawns more than 1 livemon process concurrently.

### BUG-103
* **Component:** `skytracker_onboard/sdr_manager.py` (lines 128-135, 162-167)
* **Severity:** MEDIUM
* **Observed Behavior:** During mode preemption in `start_spectrum_node` and `start_imsi_pipeline`, `self._lock` is released before calling `await self.stop_all()`, and then re-acquired.
* **Expected Behavior:** Preemption and state transitions should be fully atomic to prevent race conditions during rapid concurrent API requests.
* **Root Cause:** `asyncio.Lock` is not re-entrant; to prevent deadlocking inside `stop_all()`, the lock was released prematurely.
* **Reproduction:** Send rapid concurrent `POST /api/start/node` and `POST /api/start/imsi` requests simultaneously.
* **Impact:** Potential race condition where two callers enter `stop_all()` or begin process launch concurrently.
* **Recommended Fix:** Refactor internal teardown to a private `_stop_all_unlocked()` method callable while holding `self._lock`.
* **Test Required:** Asynchronous concurrent stress test dispatching conflicting start requests.

### BUG-104
* **Component:** `skytracker_onboard/src/immediate_assignment_catcher.py` (line 50)
* **Severity:** LOW
* **Observed Behavior:** CLI parser sets default target UDP port to `4729` (`default="4729"`).
* **Expected Behavior:** Default port should be `4733`, matching the stabilized livemon collector port.
* **Root Cause:** File was not updated when BUG-001 standardized the collector port on 4733.
* **Reproduction:** Run `immediate_assignment_catcher.py` without arguments; observe that zero packets are received from `grgsm_livemon_headless`.
* **Impact:** Orphan diagnostic tool fails to capture packets unless `-p 4733` is manually specified.
* **Recommended Fix:** Change `default="4729"` to `default="4733"` in line 50.
* **Test Required:** Synthetic GSMTAP packet test on port 4733.

---

## 17. Documentation Inconsistencies Discovered

| Doc ID | Location | Documented Text | Actual Repository Reality | Resolution Required |
| :--- | :--- | :--- | :--- | :--- |
| **DOC-001** | `docs/stabilization/FINAL_STABILIZATION_REPORT.md:6` | `**Stabilization Head Commit:** c73ef91` | Actual Git HEAD is `bdbe2e0` (which committed the stabilization docs) | Update report header to reflect `bdbe2e0` |
| **DOC-002** | `web_dashboard/script.js:19` | `// Start Heartbeat polling every 10 seconds` | `setInterval(..., 30000)` (30 seconds) | Align comment to 30 seconds |
| **DOC-003** | `skytracker_onboard/api.py:73-77` | Initial `telemetry_data["metrics"]` omits `"total_bursts"` key | `get_async_aggregate_metrics` returns `"total_bursts"` | Add `"total_bursts": 0` to initial dictionary |

---

## 18. Remaining Raspberry Pi Verification Checklist

The following physical subsystems remain **explicitly unverified** until physical Raspberry Pi hardware is connected:

| Item | Subsystem | Description | Status |
| :--- | :--- | :--- | :---: |
| **HW-01** | Wi-Fi Access Point | Physical RF broadcast of SSID `SKYTRACKER_LINK` on 2.4 GHz | `UNVERIFIED — Raspberry Pi required` |
| **HW-02** | Wi-Fi Auto-Detection | Automatic resolution of onboard Broadcom Wi-Fi (`wlan0`) | `UNVERIFIED — Raspberry Pi required` |
| **HW-03** | DHCP Assignment | `dnsmasq` / NetworkManager DHCP leasing on `192.168.4.1/24` | `UNVERIFIED — Raspberry Pi required` |
| **HW-04** | Cold Boot Systemd Order | `mosquitto` starting prior to `skytracker-api` on cold boot | `UNVERIFIED — Raspberry Pi required` |
| **HW-05** | Headless API Auto-Start | API responsive on port 8000 on headless boot without HDMI | `UNVERIFIED — Raspberry Pi required` |
| **HW-06** | RTL-SDR USB Power | 5V rail stability under sustained 500mA RF load | `UNVERIFIED — Raspberry Pi required` |
| **HW-07** | Sustained Operation | 2+ hour continuous spectrum sweep without USB bulk drop | `UNVERIFIED — Raspberry Pi required` |
| **HW-08** | Thermal Behavior | CPU thermal throttling under continuous IQ acquisition | `UNVERIFIED — Raspberry Pi required` |
| **HW-09** | Undervoltage Warning | Kernel `dmesg` check for `Under-voltage detected!` | `UNVERIFIED — Raspberry Pi required` |
| **HW-10** | Mobile Client Dashboard | Browser UI load from mobile phone connected to hotspot | `UNVERIFIED — Raspberry Pi required` |
| **HW-11** | Field Battery Endurance | Operating duration on 5V 5000mAh drone/portable battery | `UNVERIFIED — Raspberry Pi required` |

---

## 19. Recommended Next Phase: Hardening & Pi Validation

Before introducing new features (GPS, LoRa, OpenCelliD, second SDR):

1. **Remediate Secondary Findings (BUG-101 through BUG-104):**
   - Clean up `force_clear_port` shell execution in `scan-and-livemon.py`.
   - Enforce single-livemon constraint in `scan-and-livemon.py` when running with 1 SDR.
   - Refactor `SDRManager` lock to ensure atomic preemption.
   - Standardize `immediate_assignment_catcher.py` default port to 4733.
   - Clean up `wiki.html` and dead MySQL code.
2. **Execute Raspberry Pi Hardware Test Plan:**
   - Connect physical Raspberry Pi.
   - Validate Wi-Fi AP radio broadcast and mobile client DHCP connectivity.
   - Perform 2-hour thermal and USB power stability test.
3. **Begin Feature Phase (Only after Pi Validation):**
   - GPS integration for field coordinate logging.
   - OpenCelliD offline database lookup for tower geo-referencing.

---

## 20. Final Status Box

```text
========================================================
    SKYTRACKER POST-STABILIZATION AUDIT SUMMARY
========================================================
STABILIZATION:                     PASS
REGRESSION:                        PASS (43/43 Passed, 100%)
REAL RTL-SDR:                      PASS (Blog V4 Detected & Tested)
RASPBERRY PI:                      UNVERIFIED (Hardware Required)
NEW BUGS:                          4 (BUG-101, BUG-102, BUG-103, BUG-104)
DOCUMENTATION CONSISTENCY:         NEEDS REVIEW (DOC-001, DOC-002, DOC-003)
READY FOR NEXT DEVELOPMENT PHASE:  YES (Hardening & Pi Validation)
========================================================
```
