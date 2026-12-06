# SkyTracker — Feature Inventory & Status Matrix

This document provides a comprehensive inventory of all advertised, implemented, documented, and undocumented features in the SkyTracker repository.

Each feature is evaluated according to the standard audit classifications:
* 🟢 **PASS**: Tested successfully in the current environment with physical hardware.
* 🟡 **PARTIAL**: Functionality partially works, but has defects, incomplete logic, or edge-case failures.
* 🔴 **FAIL**: Implemented but broken or blocked by verified software bugs.
* ⚪ **UNVERIFIED**: Requires hardware not currently available (e.g., Raspberry Pi).
* 🔵 **NOT IMPLEMENTED**: Documented or planned, but no functional implementation exists in the codebase.
* 🟣 **SIMULATED**: Verified via mock or test simulation without full end-to-end hardware.

---

## 1. Summary Status Matrix

| ID | Feature | Documented | Implemented | Hardware Reqd | Current Status | Key Finding / Limitation |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **F-01** | RTL-SDR Detection & Tuning | Yes | Yes | RTL-SDR | 🟢 PASS | Physical Blog V4 recognized, tuned 890–960 MHz, zero dropped samples. |
| **F-02** | RTL-SDR IQ Stream Acquisition | Yes | Yes | RTL-SDR | 🟢 PASS | `wideband_scanner` and osmosdr acquire real IQ buffers smoothly. |
| **F-03** | GSM Uplink Spectrum Sweep (`gsm_node.py`) | Yes | Yes | RTL-SDR | 🟢 PASS | Sweeps 890–915 MHz, detects power spikes > -60 dBm via `rtl_power`. |
| **F-04** | MQTT Telemetry Publishing | Yes | Yes | None (Local Broker) | 🟢 PASS | Publishes RF burst events to Mosquitto on `skytracker/gsm`. |
| **F-05** | Black Box MQTT Flight Logger (`datalogger.py`)| Undocumented | Yes | None (Local Broker) | 🟢 PASS | Subscribes to `skytracker/#` and records `.jsonl` black box logs. |
| **F-06** | FastAPI REST Server (`api.py`) | Yes | Yes | None | 🟢 PASS | Uvicorn server runs on port 8000, manages processes, handles CORS. |
| **F-07** | Background Telemetry Caching Loop | Undocumented | Yes | None | 🟢 PASS | Decouples SQLite queries from UI polling every 10 seconds. |
| **F-08** | REST Endpoints (`/api/*`) | Documented (wrong prefix) | Yes | None | 🟡 PARTIAL | `/api/*` works; documented endpoints without `/api/` return 404/405. |
| **F-09** | Web Dashboard Serving & Static Assets | Yes | Yes | None | 🟢 PASS | Dashboard UI, CSS, and SVG favicon served properly by FastAPI. |
| **F-10** | Web Dashboard Status & Heartbeat | Yes | Yes | None | 🟢 PASS | Displays real-time status badges for sub-processes. |
| **F-11** | Web Dashboard RF Activity Feed | Undocumented | Yes | None | 🟢 PASS | Displays real-time bursts with timestamp, frequency, and RSSI. |
| **F-12** | Web Dashboard Observation Table | Yes | Yes | None | 🟡 PARTIAL | Table renders IMSI/MCC/MNC, but Op Name & Brand show `-` (schema bug). |
| **F-13** | Web Dashboard Cell Tower Map | Yes | Yes | None | 🔴 FAIL | `initMap()` is never invoked; map modal remains blank. Coords are dummy hashes. |
| **F-14** | Offline Field Readiness (Air-gapped) | Claimed | Partial | None | 🔴 FAIL | Dashboard fails offline due to external CDN dependencies (fonts, Leaflet, tiles). |
| **F-15** | GSM Base Station Scanner (`scan-and-livemon`) | Yes | Yes | RTL-SDR | 🟡 PARTIAL | Scans GSM900/DCS1800, but has long execution cycle and rigid band fallback. |
| **F-16** | GSM Downlink Live Monitoring to IMSI Catcher | Yes | Yes | RTL-SDR | 🔴 FAIL | Blocked by port collision (4733) and wrong destination port (4729 vs 4733). |
| **F-17** | Passive IMSI / TMSI Decoding (`simple_IMSI-catcher`)| Yes | Yes | None (Loopback) | 🟢 PASS | Successfully decodes GSMTAP packets, maps MCC/MNC, writes to SQLite. |
| **F-18** | SQLite Persistence Architecture | Yes | Yes | None | 🔴 FAIL | Split databases: `gsm_node` writes to root `./skytracker_imsis.db`, API reads onboard. |
| **F-19** | MCC/MNC Carrier Database Scraper | Yes | Yes | Internet | 🔴 FAIL | Hardcoded relative path causes FileNotFoundError; missing `bs4` in requirements. |
| **F-20** | Immediate Assignment Channel Decoder | Undocumented | Yes | None (Loopback) | 🟡 PARTIAL | Standalone script using Scapy; not integrated into unified API or dashboard. |
| **F-21** | Nuclear SDR Hardware Reset (`reset_sdr.sh`) | Yes | Yes | RTL-SDR | 🟢 PASS | Successfully kills locked SDR processes, clears ports, and resets terminal. |
| **F-22** | Unified Startup Shell Script (`start.sh`) | Yes | Yes | RTL-SDR | 🟡 PARTIAL | Works when executed with proper Python, but virtualenv has broken shebangs. |
| **F-23** | Standalone Wi-Fi AP Hotspot (`setup_ap.sh`) | Yes | Yes | Raspberry Pi Wi-Fi | ⚪ UNVERIFIED | Hardcoded `wlan0` interface; requires physical Raspberry Pi hardware. |
| **F-24** | Systemd Daemon Auto-start Services | Yes | Yes | Raspberry Pi | 🔴 FAIL | Hardcoded `/home/arun/`, missing API service, causes SDR hardware contention. |

---

## 2. Detailed Subsystem Specifications

### Subsystem A: Radio Frequency & SDR Hardware

#### Feature: RTL-SDR Detection & Physical Communication (F-01)
* **Source files:** System drivers (`librtlsdr`, `gr-osmosdr`)
* **Dependencies:** `rtl-sdr`, `gr-osmosdr`, `gnuradio`
* **Hardware requirements:** Physical RTL-SDR USB dongle (tested with RTL-SDR Blog V4)
* **Input:** USB bus enumeration (`lsusb`, `/dev/bus/usb/*`)
* **Processing:** USB control transfers, EEPROM read, tuner initialization (Rafael Micro R828D)
* **Output:** Tuner locking, sample clock configuration (2.048 MS/s and 1.0 MS/s)
* **Status:** 🟢 PASS (Verified on hardware with 0 dropped samples)

#### Feature: Wideband Spectrum Scanning & GSM Demodulation (F-02, F-15)
* **Source files:** `skytracker_onboard/src/grgsm_scanner_local.py`, `skytracker_onboard/src/scan-and-livemon.py`
* **Dependencies:** `gnuradio`, `gr-gsm`, `osmosdr`, `numpy`
* **Hardware requirements:** RTL-SDR
* **Input:** Raw RF samples at 2 MS/s centered at GSM-900 / DCS-1800 frequencies
* **Processing:** Polyphase Filter Bank (PFB) channelizer (10 channels × 200 kHz), frequency rotator (-100 kHz shift), Viterbi demodulator, BCCH/CCCH demapper, system information extraction (SI1/2/3/4)
* **Output:** Active ARFCN channel list with power (dBm), CID, LAC, MCC, MNC
* **API endpoints:** Triggered via `POST /api/start/imsi` or `POST /api/start`
* **Status:** 🟡 PARTIAL (Scanner runs and decodes on hardware, but port forwarding to livemon is broken)

#### Feature: GSM Uplink RF Energy Spike Detection (F-03)
* **Source files:** `skytracker_onboard/src/gsm_node.py`
* **Dependencies:** `rtl_power`, `sqlite3`, `paho-mqtt`
* **Hardware requirements:** RTL-SDR
* **Input:** 890 MHz – 915 MHz RF band in 1 MHz bins, 2-second integration
* **Processing:** Parses raw CSV spectrum data, extracts peak RSSI; triggers threshold comparison (> -60.0 dBm)
* **Output:** JSON payload with `device_id`, `frequency`, `rssi`, `timestamp`
* **API endpoints:** Triggered via `POST /api/start/node`
* **Database tables:** `rf_bursts`
* **Status:** 🟢 PASS (Verified on hardware; real signal spikes detected at 892 MHz)

---

### Subsystem B: Networking, Messaging & Loopback

#### Feature: Local MQTT Message Broker Telemetry (F-04, F-05)
* **Source files:** `skytracker_onboard/src/gsm_node.py`, `skytracker_onboard/src/datalogger.py`
* **Dependencies:** `mosquitto`, `paho-mqtt`
* **Hardware requirements:** None
* **Input:** RF burst detection events
* **Processing:** Pub/Sub routing via topic `skytracker/gsm`, JSON serialization, wild-card subscription `skytracker/#`
* **Output:** JSON Lines log files: `skytracker_onboard/logs/flightlog_<timestamp>.jsonl`
* **Status:** 🟢 PASS (Tested end-to-end with Mosquitto broker on localhost:1883)

#### Feature: GSMTAP UDP Downlink Packet Pipe (F-16)
* **Source files:** `grgsm_livemon_headless`, `simple_IMSI-catcher.py`
* **Dependencies:** UDP sockets, loopback interface `127.0.0.1`
* **Hardware requirements:** RTL-SDR
* **Input:** Decoded CCCH/SDCCH burst frames
* **Processing:** Packaging into GSMTAP encapsulation over UDP
* **Output:** Delivery to port 4733
* **Status:** 🔴 FAIL (Port 4733 collision between `livemon` UDP_SERVER and catcher socket; packets sent to 4729 instead)

---

### Subsystem C: Backend API & Data Persistence

#### Feature: REST API Management & Process Orchestration (F-06, F-08)
* **Source files:** `skytracker_onboard/api.py`
* **Dependencies:** `fastapi`, `uvicorn`, `aiosqlite`, `pydantic`
* **Hardware requirements:** None
* **Input:** HTTP GET/POST requests
* **Processing:** Process lifecycle tracking (`subprocess.Popen`, PGID management), process status health-checks, dynamic log streaming
* **Output:** JSON responses, HTTP status codes, static file serving
* **API endpoints:** `/api/status`, `/api/start`, `/api/start/imsi`, `/api/start/node`, `/api/stop`, `/api/data/imsis`, `/api/data/bursts`, `/api/refresh`, `/api/logs`, `/api/health`, `/api/ping`, `/api/debug`
* **Status:** 🟢 PASS for `/api/*` routes; 🟡 PARTIAL due to README URL prefix discrepancies

#### Feature: SQLite Observation & Burst Storage (F-18)
* **Source files:** `skytracker_onboard/src/simple_IMSI-catcher.py`, `skytracker_onboard/src/gsm_node.py`, `skytracker_onboard/api.py`
* **Dependencies:** `sqlite3`, `aiosqlite`
* **Database tables:**
  - `observations`: `(stamp datetime, tmsi1 text, tmsi2 text, imsi text, imsicountry text, imsibrand text, imsioperator text, mcc integer, mnc integer, lac integer, cell integer)`
  - `rf_bursts`: `(id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp DATETIME, frequency REAL, rssi REAL)`
* **Status:** 🔴 FAIL (Split databases: `gsm_node` writes to `./skytracker_imsis.db`, while `api.py` reads `skytracker_onboard/skytracker_imsis.db`)

#### Feature: Country / Carrier Code Lookup & Scraper (F-19)
* **Source files:** `skytracker_onboard/src/update_codes.py`, `skytracker_onboard/src/mcc_codes.json`
* **Dependencies:** `beautifulsoup4`, `urllib.request`
* **Input:** Wikipedia ITU region tables (2xx–7xx)
* **Processing:** HTML table extraction, MCC/MNC matching to operator/country
* **Output:** `mcc_codes.json` (dictionary mapping MCC -> MNC -> metadata)
* **API endpoints:** `POST /api/update-codes`
* **Status:** 🔴 FAIL (Hardcoded relative path fails in background; `bs4` missing from `requirements.txt`)

---

### Subsystem D: User Interface & Dashboard

#### Feature: Real-time Web Dashboard (F-09, F-10, F-11, F-12)
* **Source files:** `web_dashboard/index.html`, `web_dashboard/style.css`, `web_dashboard/script.js`
* **Dependencies:** Modern web browser
* **Input:** Periodic polling to `/api/refresh` (every 30 seconds, initial fetch on load)
* **Processing:** DOM rendering of process states, metrics, observation table, and RF burst timeline
* **Output:** Cyber-styled dark theme responsive monitoring console
* **Status:** 🟡 PARTIAL (Observation table renders `-` for operator and description; "Total Caught" metric is clamped to query limit)

#### Feature: Interactive Cell Tower Mapping (F-13)
* **Source files:** `web_dashboard/script.js` (lines 341–424), `web_dashboard/index.html` (lines 108–116)
* **Dependencies:** Leaflet.js
* **Input:** Observation rows containing MCC, MNC, LAC, Cell ID
* **Processing:** Pseudo-coordinate calculation around Hamirpur (`getDummyCoordinate`), marker aggregation, popup binding
* **Output:** Map modal with marker overlays
* **Status:** 🔴 FAIL (`initMap()` never called, map stays null and modal renders blank)

---

### Subsystem E: Deployment, Shell Scripts & Hardware Services

#### Feature: Deployment Scripts & Access Point Setup (F-21, F-22, F-23, F-24)
* **Source files:** `skytracker_onboard/start.sh`, `skytracker_onboard/reset_sdr.sh`, `skytracker_onboard/setup_ap.sh`, `skytracker_onboard/systemd/*`
* **Dependencies:** `bash`, `nmcli`, `systemd`, `fuser`, `pkill`
* **Hardware requirements:** Raspberry Pi (for AP setup and systemd deployment)
* **Status:**
  - `reset_sdr.sh`: 🟢 PASS (Verified on dev host)
  - `start.sh`: 🟡 PARTIAL (Broken shebangs in committed venv)
  - `setup_ap.sh`: ⚪ UNVERIFIED (Hardware blocked — requires Raspberry Pi Wi-Fi)
  - `systemd/`: 🔴 FAIL (Hardcoded user/paths, auto-start hardware lock)
