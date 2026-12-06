# SkyTracker — Comprehensive Bug Inventory

This document details all bugs, defects, architectural discrepancies, and reliability issues identified during the comprehensive functionality audit of the SkyTracker repository.

---

### BUG-001

* **Component:** GSM Downlink Scanner to IMSI Catcher Pipeline
* **Severity:** CRITICAL
* **File:** `skytracker_onboard/src/scan-and-livemon.py` (lines 137, 151) and `skytracker_onboard/src/simple_IMSI-catcher.py` (line 345)
* **Problem:** Port collision and packet misdirection prevent captured GSM downlink packets from ever reaching the IMSI catcher.
* **Reproduction:**
  1. Trigger IMSI tracking via API: `curl -X POST http://localhost:8000/api/start/imsi`
  2. Inspect ports using `ss -ulpn` and inspect `skytracker_onboard/logs/imsi_catcher.log` and `scan_livemon.log`.
* **Expected:** `grgsm_livemon_headless` captures GSM control channel packets and sends them as UDP client to the port where `simple_IMSI-catcher.py` is listening (e.g. 4733 or 4729).
* **Actual:**
  - `grgsm_livemon_headless` is launched with `--serverport=4733`. In `grgsm_livemon_headless` (`/usr/bin/grgsm_livemon_headless`), `--serverport` binds a `UDP_SERVER` on that port (`network.socket_pdu('UDP_SERVER', '127.0.0.1', serverport)`), while captured packets are sent as `UDP_CLIENT` to `--collectorport` (which defaults to `4729`).
  - Meanwhile, `simple_IMSI-catcher.py` binds a UDP listening socket on port 4733 (`cfg.listen_port` default 4733).
  - This results in an `[Errno 98] Address already in use` socket collision on port 4733.
  - Furthermore, `grgsm_livemon_headless` transmits its GSMTAP packets to port 4729, while `simple_IMSI-catcher.py` listens on port 4733. Zero packets reach the sniffer.
* **Likely cause:** Incomplete port consolidation during transition from multi-terminal scripts to unified API.
* **Recommended fix:** Change `scan-and-livemon.py` to pass `--collectorport=4733` and remove `--serverport=4733` (or set a distinct server port like 4730 if needed), ensuring packets transmitted by `grgsm_livemon_headless` match `simple_IMSI-catcher.py`'s listening port.

---

### BUG-002

* **Component:** Database Architecture & Persistence
* **Severity:** HIGH
* **File:** `skytracker_onboard/src/gsm_node.py` (line 32) vs `skytracker_onboard/api.py` (line 59)
* **Problem:** Split SQLite database files created due to relative path resolution.
* **Reproduction:**
  1. Start `api.py` from repository root: `skytracker_onboard/venv/bin/python3 skytracker_onboard/api.py`
  2. Start GSM Node via API: `curl -X POST http://localhost:8000/api/start/node`
  3. Query bursts via API: `curl http://localhost:8000/api/data/bursts`
* **Expected:** Newly detected RF bursts appear in the API query response and on the dashboard.
* **Actual:** `gsm_node.py` declares `DB_FILE = "skytracker_imsis.db"` (relative path). It creates and writes bursts to `/home/arunthakur/sky-tracker/skytracker_imsis.db`. Meanwhile, `api.py` specifies `DB_FILE = os.path.abspath(os.path.join(os.path.dirname(__file__), "skytracker_imsis.db"))` (`/home/arunthakur/sky-tracker/skytracker_onboard/skytracker_imsis.db`). The API reads from an older or empty database, while real-time data is saved into an isolated file in the parent folder.
* **Likely cause:** Hardcoding relative filename in `gsm_node.py` without anchoring to `__file__`.
* **Recommended fix:** Change line 32 in `gsm_node.py` to:
  `DB_FILE = os.path.abspath(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skytracker_imsis.db"))` or pass the path via environment variable/argument.

---

### BUG-003

* **Component:** Web Dashboard UI / Mapping
* **Severity:** HIGH
* **File:** `web_dashboard/script.js` (lines 13–24, 341)
* **Problem:** `initMap()` is never called, leaving the map completely uninitialized and broken.
* **Reproduction:**
  1. Open Web Dashboard: `http://localhost:8000/`
  2. Click "Open Map Locator" button.
* **Expected:** A Leaflet dark-mode map renders showing cell towers and coverage areas.
* **Actual:** The modal opens with a blank container. `leafletMap` remains `null`. `updateMap()` exits at line 367 (`if (!leafletMap ...)`). No markers are ever drawn.
* **Likely cause:** Developer defined `initMap()` at line 341 but forgot to call it within the `DOMContentLoaded` event handler or inside the `btnMap` click listener.
* **Recommended fix:** Invoke `initMap()` inside `DOMContentLoaded` or lazily upon opening the modal.

---

### BUG-004

* **Component:** Web Dashboard Observation Table
* **Severity:** HIGH
* **File:** `web_dashboard/script.js` (lines 247–248) vs `skytracker_onboard/src/simple_IMSI-catcher.py` (line 127)
* **Problem:** Schema property name mismatch causes "Op Name" and "Description" table columns to always render as `-`.
* **Reproduction:**
  1. Insert or mock an observation row into `observations` table with carrier and brand.
  2. Open dashboard table at `http://localhost:8000/`.
* **Expected:** The table displays the operator name (e.g. "AirTel") and brand (e.g. "AirTel").
* **Actual:** `script.js` looks for `row.operator` and `row.description`. The SQLite schema in `simple_IMSI-catcher.py` names these columns `imsioperator` and `imsibrand`. Because `row.operator` is undefined, `escapeHTML(row.operator || '-')` evaluates to `-`. In addition, `tmsi1` and `tmsi2` are recorded in the database but have no columns in the dashboard UI.
* **Likely cause:** Frontend and database schema were developed separately with different naming conventions.
* **Recommended fix:** Update `script.js` line 247-248 to reference `row.imsioperator` and `row.imsibrand`, and optionally add TMSI columns.

---

### BUG-005

* **Component:** Carrier Code Scraper (`update_codes.py`)
* **Severity:** HIGH
* **File:** `skytracker_onboard/api.py` (line 314) and `skytracker_onboard/requirements.txt`
* **Problem:** Hardcoded relative invocation path causes `POST /api/update-codes` to fail with `FileNotFoundError`, and `bs4` is missing from `requirements.txt`.
* **Reproduction:**
  1. Launch API from root directory: `python3 skytracker_onboard/api.py`
  2. Call `POST http://localhost:8000/api/update-codes`
  3. Inspect server stderr.
* **Expected:** Background worker runs `update_codes.py` and refreshes `mcc_codes.json`.
* **Actual:** Background worker prints: `python3: can't open file '/home/arunthakur/sky-tracker/src/update_codes.py': [Errno 2] No such file or directory`. Furthermore, `update_codes.py` imports `bs4` which is not listed in `requirements.txt`.
* **Likely cause:** Hardcoded `"src/update_codes.py"` assumption that working directory is `skytracker_onboard/`.
* **Recommended fix:** In `api.py`:
  `update_script = os.path.join(os.path.dirname(__file__), "src", "update_codes.py")`
  `subprocess.run([PYTHON_PATH, update_script])`
  Add `beautifulsoup4` to `requirements.txt`.

---

### BUG-006

* **Component:** API Documentation
* **Severity:** MEDIUM
* **File:** `skytracker_onboard/README.md` (lines 48–86) vs `skytracker_onboard/api.py` (lines 123–350)
* **Problem:** README documents all endpoints without `/api/` prefix, leading to 404/405 errors.
* **Reproduction:**
  1. Run `curl http://localhost:8000/status` (as instructed in README).
  2. Run `curl -X POST http://localhost:8000/start` (as instructed in README).
* **Expected:** Endpoints return JSON responses.
* **Actual:** `/status` returns `404 Not Found` (attempted static file lookup). `/start` returns `405 Method Not Allowed`. Actual routes are `/api/status`, `/api/start`, `/api/data/imsis`, etc.
* **Likely cause:** API routes were refactored to include `/api` prefix for frontend static asset decoupling, but documentation was not updated.
* **Recommended fix:** Update `skytracker_onboard/README.md` to reflect `/api/` prefix on all endpoints, or add redirect/alias routes in `api.py`.

---

### BUG-007

* **Component:** Virtual Environment Packaging
* **Severity:** MEDIUM
* **File:** `skytracker_onboard/venv/bin/*`
* **Problem:** Committed virtual environment contains hardcoded foreign paths (`/home/arun/`), aarch64 ELF binaries, and broken shebangs.
* **Reproduction:**
  1. Execute `skytracker_onboard/venv/bin/pip` directly from shell.
* **Expected:** Pip executes normally.
* **Actual:** Kernel returns `bash: skytracker_onboard/venv/bin/pip: cannot execute: required file not found`. The shebang is hardcoded to `#!/home/arun/sky-tracker/skytracker_onboard/venv/bin/python3`. Also, `venv/bin/python3.13` is an ARM aarch64 binary.
* **Likely cause:** Virtual environment from a Raspberry Pi was committed directly into the git repository instead of being git-ignored.
* **Recommended fix:** Add `venv/` to `.gitignore`, remove `venv/` from git tracking, and provide a clean `setup.sh` that builds a local virtualenv with `--system-site-packages` (required for GNU Radio bindings).

---

### BUG-008

* **Component:** Systemd Deployment Units
* **Severity:** MEDIUM
* **File:** `skytracker_onboard/systemd/skytracker-gsm.service` and `skytracker-logger.service`
* **Problem:** Hardcoded user (`User=arun`) and working directories (`/home/arun/...`) prevent services from running on target systems; missing service unit for `api.py`.
* **Reproduction:** Inspect unit files or attempt `systemctl enable skytracker-gsm.service`.
* **Expected:** Services use configurable template or match actual target user (`pi` or `arunthakur`).
* **Actual:** Services fail immediately on startup due to missing directory `/home/arun/skytracker_onboard`. Furthermore, the central entrypoint `api.py` has no systemd unit file at all.
* **Likely cause:** Prototype unit files written on a specific developer workstation.
* **Recommended fix:** Parameterize systemd service templates, create `skytracker-api.service`, and provide an installation script to substitute `$USER` and `$PWD`.

---

### BUG-009

* **Component:** Hardware Resource Scheduling
* **Severity:** MEDIUM
* **File:** `skytracker_onboard/systemd/skytracker-gsm.service`
* **Problem:** Continuous execution of `gsm_node.py` at boot locks RTL-SDR hardware, blocking all other modes.
* **Reproduction:**
  1. Enable and start `skytracker-gsm.service`.
  2. Launch `api.py` and call `POST /api/start/imsi`.
* **Expected:** System coordinates access to the single RTL-SDR dongle.
* **Actual:** `gsm_node.py` continuously runs `rtl_power` in a loop. When `grgsm_scanner` tries to open `rtl=0`, it fails with device busy / resource contention.
* **Likely cause:** Architecture lacks an SDR resource arbitrator or unified hardware state machine.
* **Recommended fix:** Deprecate standalone boot service for `gsm_node.py`. Let `api.py` be the sole daemon managing mode switches between IMSI tracking and spectrum scanning.

---

### BUG-010

* **Component:** Web Dashboard Offline Readiness
* **Severity:** MEDIUM
* **File:** `web_dashboard/index.html` (lines 8–11) and `web_dashboard/script.js` (line 346)
* **Problem:** External CDN dependencies fail when deployed in an autonomous, off-grid field setting (e.g. Wi-Fi AP mode or drone mount).
* **Reproduction:** Disconnect development machine from internet and open `http://localhost:8000/`.
* **Expected:** Dashboard UI and mapping interface load completely from local files.
* **Actual:** Browser fails to fetch Google Fonts, Leaflet JS (`unpkg.com`), Leaflet CSS, and CartoDB map tiles. Console throws errors, and map fails completely.
* **Likely cause:** CDN links were used for rapid prototyping without bundling local assets.
* **Recommended fix:** Download Leaflet CSS/JS and font assets into `web_dashboard/vendor/` and serve them locally from FastAPI static files. Provide cached offline raster or vector map tiles for emergency response zones.

---

### BUG-011

* **Component:** Web Dashboard Analytics
* **Severity:** LOW
* **File:** `web_dashboard/script.js` (lines 252–253)
* **Problem:** "Total Caught" metric is falsely clamped by the SQL query limit.
* **Reproduction:**
  1. Populate `observations` table with > 50 records.
  2. Refresh dashboard.
* **Expected:** "Total Caught" card displays the actual count of total rows in the database.
* **Actual:** `script.js` computes `metricTotal.textContent = imsis.length.toString()`. Since `/api/refresh` queries `LIMIT 50`, the card displays `50` even if 5,000 catches exist in the database.
* **Likely cause:** Metric calculated from client-side array instead of backend SQL aggregate query.
* **Recommended fix:** Add `"total_count": count` to `/api/refresh` computed via `SELECT COUNT(*) FROM observations`.

---

### BUG-012

* **Component:** Access Point Setup Script
* **Severity:** LOW
* **File:** `skytracker_onboard/setup_ap.sh` (line 18)
* **Problem:** Hardcoded interface name `wlan0` causes script failure on platforms with non-standard Wi-Fi interface names.
* **Reproduction:** Run `setup_ap.sh` on any Linux machine where interface is named `wlp0s20f3`, `wlan1`, or `wlx...`.
* **Expected:** Script auto-detects active Wi-Fi interface or accepts an interface argument.
* **Actual:** `nmcli` returns error that interface `wlan0` does not exist.
* **Likely cause:** Hardcoded for Raspberry Pi default interface naming.
* **Recommended fix:** Auto-detect wireless interface via `iw dev` or `nmcli device | grep wifi`, falling back to `$1` or `wlan0`.

---

### BUG-013

* **Component:** SQLite Concurrency
* **Severity:** LOW
* **File:** `skytracker_onboard/src/simple_IMSI-catcher.py`, `skytracker_onboard/src/gsm_node.py`, `skytracker_onboard/api.py`
* **Problem:** SQLite journal mode is default `DELETE` rather than Write-Ahead Logging (`WAL`), risking database lock errors.
* **Reproduction:** Query `PRAGMA journal_mode;` on `skytracker_imsis.db`. Result: `delete`.
* **Expected:** `WAL` mode enabled for concurrent reader/writer isolation.
* **Actual:** Under high GSM burst traffic, concurrent transactions between `aiosqlite` readers in `api.py` and synchronous `sqlite3` writers in `simple_IMSI-catcher.py` can produce `sqlite3.OperationalError: database is locked`.
* **Likely cause:** SQLite initialization omitted `PRAGMA journal_mode=WAL;`.
* **Recommended fix:** Execute `PRAGMA journal_mode=WAL;` and `PRAGMA synchronous=NORMAL;` upon opening database connection in all components.
