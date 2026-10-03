# SkyTracker — Comprehensive Functionality & Architecture Audit Report

**Date of Audit:** October 2, 2026  
**Auditor:** Agentic Software Engineer (DeepMind Antigravity CLI)  
**Target Repository:** `/home/arunthakur/sky-tracker`  
**Host Environment:** Linux (Ubuntu 24.04 LTS, Kernel 6.8.0-101-generic, x86_64)  
**Connected Hardware:** RTL-SDR Blog V4 (USB Realtek RTL2838 / Rafael Micro R828D)  
**Unavailable Hardware:** Raspberry Pi (hardware not connected during audit)

---

## 1. Executive Summary

This functionality audit provides an exhaustive, evidence-backed evaluation of the **SkyTracker** repository. SkyTracker is an SDR-powered cellular and radio frequency monitoring system designed to run on a portable node (such as a Raspberry Pi on an autonomous drone or mobile field unit). It advertises GSM base station scanning, downlink IMSI/TMSI tracking, RF energy burst detection across GSM uplink bands, MQTT telemetry broadcasting, local SQLite logging, and a web-based real-time dashboard.

### Audit Summary Statistics
```text
Total Features Audited:      24
🟢 PASS:                    10  (41.7%)
🟡 PARTIAL:                  5  (20.8%)
🔴 FAIL:                     8  (33.3%)
⚪ UNVERIFIED:                1  (4.2%)
🟣 SIMULATED:                 0  (0.0%)
🔵 NOT IMPLEMENTED:           0  (0.0%)
```

### High-Level Verdict
* **What Works:** Physical RTL-SDR detection, IQ acquisition, tuner frequency control across GSM-900 / DCS-1800, GSM uplink spectrum sweeping via `rtl_power`, Mosquitto MQTT message publishing, black-box JSONL flight logging (`datalogger.py`), FastAPI web server execution, dynamic status telemetry caching, and the nuclear SDR reset routines.
* **What Partially Works:** The REST API functions well under the `/api/` prefix, but returns 404/405 for all documented URLs; the observation table displays IMSI/MCC/MNC, but fails to render carrier name or brand due to database column discrepancies; the startup script works but contains foreign paths.
* **What Is Broken:**
  1. The downlink GSM scanning-to-catcher pipeline fails end-to-end due to a critical port conflict and misdirected packet routing (BUG-001).
  2. The SQLite database is split into two disjoint files because `gsm_node.py` writes to a relative path in the parent directory while the API reads from `skytracker_onboard/` (BUG-002).
  3. The interactive Leaflet cell tower map is completely non-functional because `initMap()` is never called in `script.js` (BUG-003).
  4. The carrier code updater fails with `FileNotFoundError` due to hardcoded relative paths and a missing package dependency (`bs4`) (BUG-005).
  5. The dashboard UI fails in offline/field scenarios because it relies on external internet CDNs for fonts, Leaflet libraries, and map tiles (BUG-010).
  6. The systemd service files are non-functional due to hardcoded `/home/arun/` user paths and lack a service unit for the main API (BUG-008).
* **Hardware-Blocked Functionality:** Standalone Wi-Fi Access Point configuration (`setup_ap.sh`) requires the physical Raspberry Pi Wi-Fi adapter (`wlan0`) and could not be verified on the development workstation.

---

## 2. Current Architecture & Data Flow

Through rigorous code inspection and live testing, the actual system architecture was discovered to be structured as follows:

```mermaid
flowchart TD
    subgraph Hardware ["Physical Hardware"]
        SDR["RTL-SDR Blog V4 Dongle\n(Rafael Micro R828D Tuner)"]
    end

    subgraph Acquisition ["SDR Signal Acquisition Layer"]
        RTLP["rtl_power\n(GSM-900 Uplink 890-915MHz)"]
        GRSCAN["grgsm_scanner_local.py\n(Wideband PFB Channelizer 2MS/s)"]
        GRLIVE["grgsm_livemon_headless\n(Single-Channel Demodulator 1MS/s)"]
    end

    subgraph Processing ["Signal Processing & Sniffing Layer"]
        NODE["gsm_node.py\n(Spike Detection > -60 dBm)"]
        CATCHER["simple_IMSI-catcher.py\n(Native UDP Listener / GSMTAP Parser)"]
        UPDATE["update_codes.py\n(Wikipedia Scraper -> mcc_codes.json)"]
    end

    subgraph Messaging ["Messaging & Local Loopback"]
        UDP_PORT["Loopback UDP (4729 / 4733)\n[MISCONFIGURED ROUTING]"]
        MQTT_BROKER["Mosquitto MQTT Broker\n(127.0.0.1:1883)"]
        DLOG["datalogger.py\n(Topic: skytracker/#)"]
        JSONL["flightlog_*.jsonl\n(Logs Directory)"]
    end

    subgraph Backend ["Backend & Persistence"]
        API["api.py\n(FastAPI / Uvicorn Server :8000)"]
        DB_ONBOARD["skytracker_onboard/skytracker_imsis.db\n(Observations Table)"]
        DB_ROOT["./skytracker_imsis.db (CWD)\n(rf_bursts Table - SPLIT PATH)"]
    end

    subgraph Frontend ["User Interface"]
        DASH["Web Dashboard\n(HTML5 / CSS3 / Vanilla JS)"]
        MAP["Leaflet Cell Tower Map\n[BROKEN - initMap Never Called]"]
        FEED["RF Activity Burst Feed"]
        TABLE["IMSI Observation Table\n[PARTIAL - Op/Brand Name Missing]"]
    end

    %% Flow connections
    SDR -->|RF Samples| RTLP
    SDR -->|IQ Samples| GRSCAN
    SDR -->|IQ Samples| GRLIVE

    RTLP -->|CSV Telemetry| NODE
    NODE -->|Pub: skytracker/gsm| MQTT_BROKER
    MQTT_BROKER -->|Sub: skytracker/#| DLOG
    DLOG -->|Append JSON Lines| JSONL

    NODE -.->|Split Write| DB_ROOT
    GRSCAN -->|Active ARFCNs| GRLIVE
    GRLIVE -.->|UDP Port 4729| UDP_PORT
    UDP_PORT x-.-x|Listening on 4733 (Collision)| CATCHER
    CATCHER -->|Insert Rows| DB_ONBOARD

    API -->|Process Orchestration| GRLIVE
    API -->|Process Orchestration| CATCHER
    API -->|Process Orchestration| NODE
    API -->|Background Telemetry Loop 10s| DB_ONBOARD
    API -.->|Misses Bursts in Split DB| DB_ROOT

    API -->|HTTP REST /api/*| DASH
    DASH --> TABLE
    DASH --> FEED
    DASH --> MAP
```

---

## 3. Hardware Status

### 3.1 RTL-SDR Physical Hardware
* **Status:** 🟢 **PASS** (Fully Operational)
* **Connected Device:** Realtek Semiconductor Corp. RTL2838 DVB-T / RTLSDRBlog Blog V4 (Serial: `00000001`)
* **Tuner:** Rafael Micro R828D
* **Driver:** `librtlsdr` 2.0.2 / Kernel driver `dvb_usb_rtl28xxu` successfully detached by userspace.
* **USB Bus Address:** Bus 003, Device 005 (`/dev/bus/usb/003/005`, group `plugdev`, permissions `rw-rw----+`).
* **Supported Gains:** 29 gain steps (0.0 dB to 49.6 dB).
* **Sample Rates Verified:** 2.048 MS/s, 2.000 MS/s, 1.000 MS/s.
* **Sample Loss:** Measured 0 lost samples over physical streaming benchmarks (`rtl_test -p`).

### 3.2 Raspberry Pi
* **Status:** ⚪ **BLOCKED — Raspberry Pi unavailable during this audit.**
* **Details:** The Raspberry Pi hardware is not connected. All Pi-specific components (e.g. NetworkManager standalone AP setup on `wlan0`, GPIO pins, hardware power supply current draw, thermal throttling under ARM Cortex-A72/A76, and systemd multi-user service booting) cannot be verified on the host machine.
* Any simulated or static findings are explicitly distinguished below.

---

## 4. RTL-SDR Test Results

Physical hardware verification was performed directly on the connected RTL-SDR Blog V4 dongle:

```text
RTL-SDR Diagnostic Summary:
Detection:             PASS  (Bus 003 Device 005, ID 0bda:2838)
Communication:         PASS  (librtlsdr userspace control verified)
Driver Availability:   PASS  (R828D tuner driver active)
Tuning (GSM-900):      PASS  (Locked to 890-915 MHz and 935-960 MHz)
Tuning (DCS-1800):     PASS  (Locked to 1805-1880 MHz)
IQ Acquisition:        PASS  (Gnuradio osmosdr source acquired 15 zero-copy buffers)
Spectrum Acquisition:  PASS  (rtl_power logged 25 FFT bins across 890M-915M)
Continuous Streaming:  PASS  (2.048 MS/s async mode verified, 0 dropped samples)
Device Reset:          PASS  (reset_sdr.sh cleanly releases kernel locks)
Contention Behavior:   PASS  (Aggressive cleanup kills orphan processes and clears ports)
```

---

## 5. GSM Scanning & Signal Processing Audit

### 5.1 GSM Band Support
The scanning subsystem supports:
* Primary Band: **GSM900** (Uplink: 890–915 MHz, Downlink: 935–960 MHz, ARFCNs 1–124, 975–1023)
* Secondary Band (Fallback): **DCS1800** (Uplink: 1710–1785 MHz, Downlink: 1805–1880 MHz, ARFCNs 512–885)
* Additional band enumerations in `grgsm_scanner_local.py`: GSM850, PCS1900, GSM450, GSM480, GSM-R.

### 5.2 Spectrum Sweep (`gsm_node.py`)
* **Status:** 🟢 **PASS**
* **Verification:** Executed `rtl_power -f 890M:915M:1M -i 2 -1`. Tuned through 25 hops in 1 MHz increments.
* **Findings:** Successfully detected real live cellular transmissions at 892.0 MHz with an RSSI of -4.96 dBm (well above the -60.0 dBm threshold). Successfully packaged into JSON telemetry and published over MQTT.

### 5.3 Downlink Channel Detection (`grgsm_scanner_local.py`)
* **Status:** 🟡 **PARTIAL**
* **Verification:** Flowgraph runs `wideband_scanner` at 2.0 MS/s with a 10-channel Polyphase Filter Bank (PFB). Rotates central frequency by -100 kHz.
* **Findings:** Gnuradio blocks compile and initialize without error. However, a full GSM900 band scan at speed 15 requires over 3 minutes of sequential tuning. If no towers are found in GSM900, it attempts DCS1800.

### 5.4 Downlink Packet Loopback to IMSI Catcher (BUG-001)
* **Status:** 🔴 **FAIL**
* **Verification:** Inspected `scan-and-livemon.py` lines 137/151 and `simple_IMSI-catcher.py` line 345.
* **Exact Problem:**
  - `grgsm_livemon_headless` sends GSMTAP packets to `--collectorport` (default `4729`).
  - `scan-and-livemon.py` only specifies `--serverport=4733`, leaving `--collectorport` at `4729`.
  - `simple_IMSI-catcher.py` listens on UDP port `4733`.
  - Result: No packets ever arrive at `simple_IMSI-catcher.py`. In addition, both processes attempt to bind port 4733, triggering socket contention (`[Errno 98] Address already in use`).

---

## 6. MQTT & Communication Audit

```text
Publisher                Topic             Subscriber       Consumer Action
------------------------------------------------------------------------------------------------------
gsm_node.py        -->   skytracker/gsm   --> datalogger.py --> Appends to logs/flightlog_*.jsonl
(Port: 1883)             (QoS: 1)             (skytracker/#)    (Black Box drone recording)
```

* **Broker Status:** Mosquitto 2.0.18 running natively on `127.0.0.1:1883`.
* **Publishing Test:** Verified end-to-end. Published sample telemetry; verified delivery.
* **DataLogger Test:** Verified end-to-end. `datalogger.py` created `logs/flightlog_20261002_193037.jsonl` and recorded JSON payloads with injected `_topic` tags.
* **Broker Offline Behavior:** Both `gsm_node.py` and `datalogger.py` implement robust reconnect loops catching `ConnectionRefusedError` and retrying every 5 seconds without crashing.
* **Architectural Disconnect:** Neither `api.py` nor `web_dashboard` connects to MQTT. The dashboard obtains burst data via SQLite queries rather than real-time MQTT WebSockets.

---

## 7. Backend / API Audit

The API server was launched via `api.py` and tested across 25 endpoint variations:

| Endpoint | Method | Expected | Actual | Status | Database Action | Issues Found |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `/status` | GET | Status JSON | 404 Not Found | 🔴 FAIL | None | README omits `/api/` prefix (BUG-006) |
| `/start` | POST | Start JSON | 405 Not Allowed | 🔴 FAIL | None | README omits `/api/` prefix (BUG-006) |
| `/data/imsis` | GET | IMSI list | 404 Not Found | 🔴 FAIL | None | README omits `/api/` prefix (BUG-006) |
| `/stop` | POST | Stop JSON | 405 Not Allowed | 🔴 FAIL | None | README omits `/api/` prefix (BUG-006) |
| `/update-codes`| POST | Update JSON | 405 Not Allowed | 🔴 FAIL | None | README omits `/api/` prefix (BUG-006) |
| `/api/health` | GET | `{"status":"ok"}` | `{"status":"ok"}` | 🟢 PASS | None | None |
| `/api/ping` | GET | `{"ping":"pong"}` | `{"ping":"pong"}` | 🟢 PASS | None | None |
| `/api/debug` | GET | Debug metadata | Debug metadata | 🟢 PASS | None | None |
| `/api/status` | GET | Process dict | `{"status":{...}}` | 🟢 PASS | Checks Popen state | None |
| `/api/refresh`| GET | Cached snapshot | Telemetry dict | 🟢 PASS | Reads memory cache | Sub-10ms response time |
| `/api/data/imsis`| GET | IMSIs list | `{"imsis":[...]}` | 🟢 PASS | `SELECT * FROM observations` | Empty list when DB has 0 rows |
| `/api/data/imsis?limit=10`| GET | 10 IMSIs | `{"imsis":[...]}` | 🟢 PASS | Parameterized SQL query | None |
| `/api/data/imsis?limit=inv`| GET | 422 Error | 422 Unprocessable | 🟢 PASS | None | FastAPI input validation works |
| `/api/data/bursts`| GET | Bursts list | `{"bursts":[...]}` | 🟢 PASS | `SELECT * FROM rf_bursts` | Reads onboard DB, not split root DB |
| `/api/data/bursts?limit=inv`| GET | 422 Error | 422 Unprocessable | 🟢 PASS | None | FastAPI input validation works |
| `/api/logs` | GET | Combined logs | `{"logs":[...]}` | 🟢 PASS | Reads `.log` files in `logs/` | None |
| `/api/start/imsi`| POST | 200 Started | 200 Started | 🟢 PASS | Spawns scanner & catcher | Fails to verify catcher survival |
| `/api/start/node`| POST | 200 Started | 200 Started | 🟢 PASS | Spawns `gsm_node.py` | None |
| `/api/stop` | POST | 200 Stopped | 200 Stopped | 🟢 PASS | Kills process groups | None |
| `/api/update-codes`| POST | 200 Queued | 200 Queued | 🔴 FAIL | Background task | Task crashes with `FileNotFoundError` (BUG-005) |
| `/` | GET | Dashboard HTML | HTML page served | 🟢 PASS | None | None |
| `/style.css` | GET | CSS stylesheet | CSS served | 🟢 PASS | None | None |
| `/script.js` | GET | JS script | JS served | 🟢 PASS | None | None |
| `/favicon.ico`| GET | SVG Favicon | SVG image served | 🟢 PASS | None | None |
| `/api/unknown`| GET | 404 Error | 404 Not Found | 🟢 PASS | None | None |

---

## 8. Database Results

### 8.1 Schema Verification
The SQLite database `skytracker_imsis.db` contains two primary tables:

```sql
-- Table: observations (Holds caught cellular identities)
CREATE TABLE observations (
    stamp datetime,
    tmsi1 text,
    tmsi2 text,
    imsi text,
    imsicountry text,
    imsibrand text,
    imsioperator text,
    mcc integer,
    mnc integer,
    lac integer,
    cell integer
);

-- Table: rf_bursts (Holds spectrum energy spikes)
CREATE TABLE rf_bursts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp DATETIME,
    frequency REAL,
    rssi REAL
);
```

### 8.2 Database Findings
1. **Split Path Vulnerability (BUG-002):** `gsm_node.py` uses relative path `DB_FILE = "skytracker_imsis.db"`, creating a second database in the working directory (e.g. repo root), while `api.py` reads `skytracker_onboard/skytracker_imsis.db`.
2. **Missing Indexes:** Neither table contains indexes on `stamp` or `timestamp`. Over long surveillance flights with thousands of observations, `ORDER BY stamp DESC LIMIT 50` will degrade in performance.
3. **Journal Mode (BUG-013):** Current journal mode is default `DELETE`. Under high-speed burst reception, concurrent reads by `aiosqlite` and writes by `simple_IMSI-catcher.py` can cause `database is locked` errors.
4. **Column Naming Disconnect (BUG-004):** Columns are named `imsioperator` and `imsibrand`, whereas `script.js` expects `operator` and `description`.

---

## 9. Web Dashboard Audit

### 9.1 Dashboard Feature Testing
* **Page Loading:** 🟢 PASS. Modern, clean cyber-dark theme with status panels, metric cards, and responsive glass panels.
* **Process Status Indicators:** 🟢 PASS. Badges correctly reflect real-time states (`running`, `stopped`, `unknown`).
* **RF Activity Burst Feed:** 🟢 PASS. Correctly renders timestamp, frequency, and dBm strength.
* **Observation Table:** 🟡 PARTIAL. Correctly updates timestamp, IMSI, MCC, and MNC. However, Operator Name and Description columns always display `-` due to property mismatches.
* **Metrics Summary Cards:** 🟡 PARTIAL. "Total Caught" is clamped to 50 because it counts the length of the returned array rather than querying `SELECT COUNT(*)` on the database.
* **Cell Tower Map Modal:** 🔴 FAIL. The button opens the modal, but the Leaflet map container is blank because `initMap()` is never called in `script.js`.
* **Field / Air-gapped Operation:** 🔴 FAIL. The dashboard cannot function without internet access due to external CDN dependencies on Google Fonts, Leaflet JS (`unpkg.com`), and CartoDB tile servers.

---

## 10. Deployment & Shell Script Audit

### 10.1 `setup_ap.sh`
* **Status:** ⚪ **UNVERIFIED (Requires Raspberry Pi)**
* **Analysis:** Attempts to create a Wi-Fi hotspot named `SKYTRACKER_LINK` on interface `wlan0` using `nmcli`. On the development workstation, the Wi-Fi interface is `wlp0s20f3`, causing immediate failure. Cannot be safely verified without physical Pi hardware.

### 10.2 `reset_sdr.sh`
* **Status:** 🟢 **PASS**
* **Analysis:** Successfully resets terminal settings (`stty sane`), terminates orphan radio processes (`grgsm_scanner`, `grgsm_livemon_headless`, `simple_IMSI-catcher.py`, `scan-and-livemon.py`, `gsm_node.py`, `rtl_power`, `rtl_sdr`, `rtl_test`), and clears UDP ports 4729 and 4733.

### 10.3 `start.sh`
* **Status:** 🟡 **PARTIAL**
* **Analysis:** Script structure is solid (zero buffering, lockfile tracking, trap handlers for clean shutdown, automatic health-check waiting). However, it relies on the committed `venv/` which contains broken shebangs (`/home/arun/`) and aarch64 ARM binaries.

### 10.4 Systemd Service Units
* **Status:** 🔴 **FAIL**
* **Analysis:**
  - `skytracker-gsm.service` and `skytracker-logger.service` have hardcoded paths to `/home/arun/skytracker_onboard/` and run as `User=arun`.
  - There is NO systemd unit file for the main application orchestrator `api.py`.
  - If `skytracker-gsm.service` starts at boot, it locks the RTL-SDR hardware, preventing `api.py` from functioning.

---

## 11. Performance & Resource Audit

* **API Idle Resource Usage:** CPU: ~0.5%, RAM: 48.9 MB RSS.
* **API Latency:** Sub-10ms for cached `/api/refresh` responses.
* **RTL-SDR Streaming Throughput:** Stable 2.048 MS/s with 0 lost samples.
* **Wideband Scanner Load:** Consumes ~150–200% CPU on host x86_64 during active PFB filter sweeps. On a Raspberry Pi, this will load all 4 cores to near 100%, necessitating active fan cooling and thermal throttling awareness.
* **Socket Buffer Size:** `simple_IMSI-catcher.py` sets socket `SO_RCVBUF` to 4 MB (line 328), effectively preventing UDP overrun packet drops during high bursts.

---

## 12. Security & Privacy Audit

1. **Unprotected Subscriber PII:** IMSIs and TMSIs are unique mobile subscriber identifiers. Under global privacy frameworks (GDPR), IMSIs are considered personal data. The API serves all captured IMSIs in plaintext without authentication or masking over port 8000.
2. **Wildcard CORS (`allow_origins=["*"]`):** Allows any external browser page to make background cross-origin requests to `http://localhost:8000/api/*`.
3. **Network Binding (`0.0.0.0`):** `api.py` binds to all network interfaces without authentication. Anyone on the local network or Wi-Fi hotspot can trigger radio resets and read captured surveillance data.
4. **Hardcoded Hotspot Passphrase:** `setup_ap.sh` hardcodes WPA-PSK passphrase `"rescueadmin"`.
5. **Subprocess Shell Injection:** `scan-and-livemon.py` line 106 uses `subprocess.run(f"lsof -t -i:{port} | xargs kill -9", shell=True)`. While `port` is currently internal, `shell=True` should be replaced with native Python socket checks or safe list-based process killing.

---

## 13. Missing & Incomplete Features

1. **Integrated Immediate Assignment Catcher:** `immediate_assignment_catcher.py` exists in `src/` to decode SDCCH hopping and ARFCN allocations, but is completely omitted from `api.py`, `start.sh`, and the web dashboard.
2. **Real GPS Geolocation:** The project contains no GPS acquisition module (e.g. NMEA parser or `gpsd` client). The cell tower locator relies on deterministic pseudo-random hash offsets around Hamirpur, Himachal Pradesh.
3. **Database Maintenance / Data Retention:** No pruning or TTL cleanup exists for the `observations` or `rf_bursts` SQLite tables.
4. **Unified API Systemd Unit:** No systemd service exists to manage `api.py` as an automatic background daemon on boot.

---

## 14. Hardware-Blocked Features (Requiring Raspberry Pi)

The following components could not be physically verified due to the Raspberry Pi being unavailable:

```text
BLOCKED / UNVERIFIED — Requires Raspberry Pi:
1. Wi-Fi Access Point creation via NetworkManager (setup_ap.sh on wlan0)
2. Standalone field deployment on 192.168.4.1 subnet
3. Raspberry Pi thermal behavior and throttling during continuous wideband scans
4. USB power bus stability under sustained 500mA SDR current draw on Pi 4/5
5. Systemd boot orchestration across cold power-cycles on Raspberry Pi OS
6. Headless automatic startup without keyboard/monitor
```

---

## 15. Technical Debt Inventory

1. **Committed Virtual Environment:** `skytracker_onboard/venv` contains 64-bit ARM binaries and foreign paths committed to git.
2. **Path Hardcoding:** Multiple scripts assume either `/home/arun/` or specific execution working directories (`src/...` vs `skytracker_onboard/src/...`).
3. **Missing Automated Test Suite:** The repository contains zero unit tests, integration tests, or mock SDR tests (`pytest` is unused).
4. **Redundant Code:** `grgsm_scanner_local.py` is a 800-line monolithic vendor file containing duplicated upstream gr-gsm code with only two minor patches.
5. **Documentation Drift:** `README.md` and `skytracker_onboard/README.md` describe outdated API route signatures and omit critical components like the burst feed.

---

## 16. Development Roadmap Summary

A detailed, actionable 5-phase roadmap is documented in [`SKYTRACKER_NEXT_STEPS.md`](file:///home/arunthakur/sky-tracker/SKYTRACKER_NEXT_STEPS.md):

* **Phase 1 — Critical Fixes:** Fix port collision and packet routing (BUG-001); unify database paths (BUG-002); fix carrier scraper path (BUG-005); clean venv from git (BUG-007).
* **Phase 2 — Core Functionality:** Align API route signatures (BUG-006); fix frontend schema mapping (BUG-004); implement single SDR state machine arbitrator; aggregate database metrics.
* **Phase 3 — Dashboard Usability:** Initialize Leaflet map (BUG-003); bundle local offline vendor assets (BUG-010); add interactive spectrum sweep chart.
* **Phase 4 — Raspberry Pi Integration:** Validate Wi-Fi AP hotspot on physical `wlan0`; create `skytracker-api.service`; test thermal and USB stability under power cycles.
* **Phase 5 — Advanced Features:** Real GPS integration; local OpenCelliD offline resolution; RF survivor anomaly indicators; LoRa long-range emergency telemetry.
