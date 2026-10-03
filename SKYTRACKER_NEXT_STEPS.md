# SkyTracker — Recommended Development & Fix Roadmap

This roadmap defines the priority execution sequence to bring SkyTracker from its current prototype state to a robust, demonstrable, mission-ready RF situational awareness platform.

---

## Phase 1 — Critical Fixes (Immediate Priority)
*Objective: Unblock broken core pipelines and fix critical defects that prevent basic software execution.*

### 1.1 Fix Downlink Port Forwarding & Socket Collision (BUG-001)
- **Files:** `skytracker_onboard/src/scan-and-livemon.py`, `skytracker_onboard/src/simple_IMSI-catcher.py`
- **Actions:**
  1. Standardize the loopback communication UDP port to `4733` across all components.
  2. In `scan-and-livemon.py`, change `grgsm_livemon_headless` arguments: pass `--collectorport=4733` (the port where livemon sends decoded GSMTAP packets).
  3. Ensure `grgsm_livemon_headless` does NOT bind `--serverport=4733`, which conflicts with the socket bound by `simple_IMSI-catcher.py`. Either omit `--serverport` or bind it to an unused loopback port (e.g., 4731).
  4. Verify packet flow using `tcpdump -i lo -nn udp port 4733` to confirm live GSMTAP frames reach `simple_IMSI-catcher.py`.

### 1.2 Unify Database Path Resolution (BUG-002)
- **Files:** `skytracker_onboard/src/gsm_node.py`, `skytracker_onboard/api.py`
- **Actions:**
  1. Replace relative path `DB_FILE = "skytracker_imsis.db"` in `gsm_node.py` with an absolute path resolved relative to the module root:
     ```python
     DB_FILE = os.path.abspath(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skytracker_imsis.db"))
     ```
  2. Ensure both `api.py` and `gsm_node.py` reference the exact same database file (`skytracker_onboard/skytracker_imsis.db`).
  3. Enable SQLite WAL mode (`PRAGMA journal_mode=WAL;`) and timeout handling (`timeout=10.0`) in both writers to eliminate database locks.

### 1.3 Fix Relative Execution Path for Code Updater (BUG-005)
- **Files:** `skytracker_onboard/api.py`, `skytracker_onboard/requirements.txt`
- **Actions:**
  1. In `api.py`, resolve `update_codes.py` using `os.path.join(os.path.dirname(__file__), "src", "update_codes.py")`.
  2. Use `PYTHON_PATH` (`sys.executable`) rather than system `"python3"` to ensure execution inside the virtualenv.
  3. Add `beautifulsoup4` to `requirements.txt`.

### 1.4 Clean Up Virtual Environment from Git Tracking (BUG-007)
- **Files:** `.gitignore`, `skytracker_onboard/venv`
- **Actions:**
  1. Add `venv/`, `*.pyc`, `__pycache__/`, `logs/*.log`, `logs/*.jsonl`, and `*.db` to `.gitignore`.
  2. Remove tracked `skytracker_onboard/venv` from git.
  3. Create a standardized `install_dependencies.sh` script that installs APT packages (`rtl-sdr`, `gr-gsm`, `mosquitto`, `librtlsdr-dev`) and initializes a local virtualenv using `python3 -m venv --system-site-packages venv`.

---

## Phase 2 — Core Functionality & Reliability
*Objective: Guarantee stability, process lifecycle integrity, and accurate data handling.*

### 2.1 Align API Endpoints with Documentation (BUG-006)
- **Files:** `skytracker_onboard/README.md`, `skytracker_onboard/api.py`
- **Actions:**
  1. Update `skytracker_onboard/README.md` to document the correct endpoints:
     - `GET /api/status`
     - `POST /api/start/imsi`
     - `POST /api/start/node`
     - `POST /api/stop`
     - `GET /api/data/imsis`
     - `GET /api/data/bursts`
     - `GET /api/refresh`
  2. In `api.py`, add legacy alias routes without `/api/` (e.g. `@app.get("/status")`, `@app.post("/start")`) that route to the canonical handlers with deprecation warnings.

### 2.2 Synchronize Frontend Table Columns with Database Schema (BUG-004)
- **Files:** `web_dashboard/script.js`, `web_dashboard/index.html`
- **Actions:**
  1. Update `script.js` line 247-248 to correctly read `row.imsioperator` (Operator Name) and `row.imsibrand` (Brand Name).
  2. Add columns to `index.html` for `TMSI-1`, `TMSI-2`, `LAC`, and `Cell ID` to display the rich telemetry already logged by `simple_IMSI-catcher.py`.
  3. Add a fallback to render TMSI observations when IMSI is unencrypted/unallocated.

### 2.3 SDR Hardware Arbitration & Mode Switching
- **Files:** `skytracker_onboard/api.py`
- **Actions:**
  1. Enforce a single state machine in `api.py` with states: `IDLE`, `IMSI_SCANNING`, `IMSI_HOPPING`, `GSM_NODE_SWEEPING`.
  2. Prevent concurrent execution of `gsm_node` and `scan_livemon`, gracefully stopping the active radio mode before switching.
  3. Add health-check watchdog to verify that child processes are actively producing logs; automatically trigger soft restart if a process hangs.

### 2.4 Accurate Metrics Aggregation (BUG-011)
- **Files:** `skytracker_onboard/api.py`, `web_dashboard/script.js`
- **Actions:**
  1. In `api.py` `/api/refresh`, include database aggregates:
     - `total_observations`: `SELECT COUNT(*) FROM observations`
     - `unique_imsis`: `SELECT COUNT(DISTINCT imsi) FROM observations WHERE imsi IS NOT NULL`
     - `unique_tmsis`: `SELECT COUNT(DISTINCT tmsi1) FROM observations WHERE tmsi1 IS NOT NULL`
  2. In `script.js`, bind these aggregate numbers directly to the metric cards.

---

## Phase 3 — Web Dashboard & Offline Field Usability
*Objective: Transform the web dashboard into an autonomous, offline-capable interface suitable for disaster and field deployment.*

### 3.1 Fix Leaflet Map Initialization & Modal Lifecycle (BUG-003)
- **Files:** `web_dashboard/script.js`
- **Actions:**
  1. Call `initMap()` immediately on `DOMContentLoaded` or when the modal button is pressed.
  2. When the modal opens, call `leafletMap.invalidateSize()` after DOM reflow to prevent gray/unrendered tiles.
  3. Bind popups with tower information, detected signal power, and associated TMSI/IMSI subscriber counts.

### 3.2 Bundle All Assets Locally for Air-gapped Offline Operation (BUG-010)
- **Files:** `web_dashboard/index.html`, `web_dashboard/vendor/`
- **Actions:**
  1. Download Leaflet JS (`leaflet.js`) and CSS (`leaflet.css`, images) into `web_dashboard/vendor/leaflet/`.
  2. Bundle font files locally or use standard system sans-serif fonts (`system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif`).
  3. Cache map tiles locally for mission zones (using MBTiles or offline Slippy map directory) or support vector offline tile servers.

### 3.3 Enhanced Signal & Spectrum Visualization
- **Files:** `web_dashboard/index.html`, `web_dashboard/script.js`, `web_dashboard/style.css`
- **Actions:**
  1. Add an interactive Chart.js or canvas-based spectrum sweep graph showing the 890–915 MHz GSM uplink spectrum in real time.
  2. Add RSSI visual heat indicators (green/yellow/red) next to detected cell towers and bursts.
  3. Add live filter and search controls to the observation table (by operator, MCC, or IMSI prefix).

---

## Phase 4 — Raspberry Pi Hardware Integration
*Objective: Verify and validate physical deployment when the Raspberry Pi becomes available.*

### 4.1 Access Point & Networking Validation (F-23, BUG-012)
- **Files:** `skytracker_onboard/setup_ap.sh`
- **Verification steps:**
  1. Test `setup_ap.sh` on Raspberry Pi OS with physical Wi-Fi interface.
  2. Update script to detect wireless interface name automatically (`wlan0` vs other names).
  3. Verify DHCP server assignment on `192.168.4.1/24`.
  4. Connect a mobile phone/laptop to `SKYTRACKER_LINK` hotspot with password `rescueadmin` and open `http://192.168.4.1:8000/`.

### 4.2 Systemd Unit Packaging & Boot Orchestration (BUG-008, BUG-009)
- **Files:** `skytracker_onboard/systemd/`
- **Verification steps:**
  1. Create `skytracker-api.service` as the single primary systemd unit:
     ```ini
     [Unit]
     Description=SkyTracker Central API & Downlink Service
     After=network.target mosquitto.service
     Requires=mosquitto.service

     [Service]
     Type=simple
     User=%I
     WorkingDirectory=/home/%I/sky-tracker/skytracker_onboard
     ExecStart=/home/%I/sky-tracker/skytracker_onboard/venv/bin/python api.py
     Restart=always
     RestartSec=5

     [Install]
     WantedBy=multi-user.target
     ```
  2. Disable auto-start of `skytracker-gsm.service` at boot to avoid SDR hardware contention; let `api.py` manage the hardware.
  3. Verify system survival across a complete power-cycle:
     `Power On -> Boot -> Mosquitto starts -> SkyTracker API starts -> RTL-SDR detected -> Wi-Fi AP active -> Dashboard reachable`.

### 4.3 Pi Thermal & USB Power Validation
- **Actions:**
  1. Monitor CPU temperature (`vcgencmd measure_temp`) during full wideband scans (`samp_rate=2e6`).
  2. Verify USB power supply stability (ensure RTL-SDR does not brownout or reset due to 500mA USB current draw).
  3. Optimize CPU usage by ensuring `-s 1000000` is used for single-channel demodulation on Pi 4 / Pi Zero 2W.

---

## Phase 5 — Advanced Features (RF & Disaster-Response Platform)
*Objective: Evolve SkyTracker into a multi-purpose emergency response and RF intelligence system.*

### 5.1 Real GPS Hardware Integration & RF Geolocation
- Interface with a USB/UART NMEA GPS receiver (e.g. u-blox NEO-6M/NEO-8M) via `gpsd`.
- Replace dummy hash coordinates (`getDummyCoordinate`) with real GPS coordinates of the drone/station at the exact time of signal reception.
- Correlate RF burst signal strength with GPS position to generate real RF heatmaps and approximate transmitter location via trilateration.

### 5.2 Real OpenCelliD Base Station Resolution
- Cache regional OpenCelliD CSV databases locally on the Pi.
- Resolve real physical tower latitude and longitude from MCC, MNC, LAC, and Cell ID without needing an internet connection.

### 5.3 RF Anomaly & Search-and-Rescue (SAR) Indicators
- Implement baseline RF noise floor learning.
- Detect abnormal RF uplink spikes in unpopulated or disaster-struck zones (e.g. avalanche, earthquake, wilderness rescue) indicating survivor mobile devices searching for signal.
- Generate audible and visual SAR alert banners on the dashboard.

### 5.4 Multi-SDR & Long-Range Telemetry (LoRa)
- Support secondary SDR (e.g. one SDR dedicated to continuous wideband spectrum scanning, second SDR dedicated to IMSI capture).
- Integrate LoRa transceiver (e.g. SX1262 / SX1276) to broadcast compact emergency telemetry (victim count, highest RSSI, GPS location) over 10+ km back to a ground station without Wi-Fi.
