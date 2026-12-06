# SkyTracker — Manual Usage & Testing Guide

## 1. Document Information

* **Project:** SkyTracker (GSM Telemetry, IMSI Auditing & RF Node)
* **Current Branch:** `pi-validation-integration`
* **Current Commit:** `389a475e9d3c5c5f0d738aed4e0c491d4234bf4a` (short: `389a475`)
* **Target Hardware:** Raspberry Pi 4 Model B Rev 1.5 (8 GB LPDDR4 RAM, Broadcom BCM2711 aarch64)
* **Connected SDR:** 1x RTL-SDR Blog V4 (`0bda:2838`, Rafael Micro R828D tuner, SN `00000001`)
* **Operating System & Kernel:** Debian GNU/Linux 13 (trixie) / Linux 6.12.75+rpt-rpi-v8 #1 SMP PREEMPT
* **Software Runtime:** Python 3.13.5 (virtualenv: `/home/arun/sky-tracker/skytracker_onboard/venv`), GNU Radio 3.10.12.0, gr-gsm 0.42.2, Mosquitto 2.0.x
* **Purpose of this Guide:** Provides an exact, step-by-step operational handbook and manual testing manual for a human operator deploying, verifying, and controlling the current SkyTracker software on physical Raspberry Pi hardware.

### Operational Scope & Boundaries

| Category | Description |
| :--- | :--- |
| **Implemented & Verified** | Single-SDR arbitration (SDRManager), REST API lifecycle, background telemetry caching, SQLite WAL database, offline web dashboard, Leaflet map caching, synthetic GSMTAP/IMSI pipelines, cold boot auto-start via systemd, raw IQ capture, thermal and power telemetry, 56 passing automated tests. |
| **Implemented but Operationally Restricted** | Wi-Fi standalone Access Point configuration (`setup_ap.sh`). Syntax and device auto-detection are verified; however, activating the AP on `wlan0` when `wlan0` is the active SSH uplink severs headless management. It should only be enabled when Ethernet (`eth0`) or a local display/console is connected. |
| **Intentionally Deferred / Out of Scope** | Secondary SDR hardware (SkyTracker is strictly a single-SDR system; concurrent multi-dongle capture is unsupported), cellular payload interception/decryption (the system only audits unencrypted Layer 3 identity signaling), and physical drone flight battery endurance testing. |

---

## 2. System Overview

SkyTracker is an autonomous GSM identity auditor and RF spectrum monitoring system designed for field deployment. The software coordinates a single physical RTL-SDR Blog V4 dongle, arbitrating hardware access so that spectrum sweeping and cellular monitoring never collide.

```text
                      ┌────────────────────────────────────────┐
                      │        Raspberry Pi 4 Model B          │
                      └──────────────────┬─────────────────────┘
                                         │
        ┌────────────────────────────────┼────────────────────────────────┐
        │                                │                                │
        ▼                                ▼                                ▼
┌─────────────────┐            ┌───────────────────┐            ┌───────────────────┐
│ RTL-SDR Blog V4 │            │ Mosquitto Broker  │            │  SQLite Database  │
│ (USB 3.0 Dongle)│            │  (127.0.0.1:1883) │            │ (WAL Concurrency) │
└───────┬─────────┘            └─────────▲─────────┘            └─────────▲─────────┘
        │                                │                                │
        ▼                                │ Publish                        │ Read/Write
┌──────────────────────────────────────┐ │ events                         │
│             SDRManager               │ │                                │
│    (Single-Device State Machine)     ├─┼────────────────────────────────┤
│                                      │ │                                │
│ ├─► IMSI Pipeline:                   │ │                                │
│ │   scan-and-livemon.py ──UDP 4733──►│ │ simple_IMSI-catcher.py ────────┤
│ │                                    │ │                                │
│ └─► Spectrum Sweeping:               │ │                                │
│     gsm_node.py ──rtl_power──────────┴─┘                                │
└───────────────────▲─────────────────────────────────────────────────────┘
                    │
                    │ Process & Mode Control
                    │
┌───────────────────┴─────────────────────────────────────────────────────┐
│                       SkyTracker Central API                            │
│                      (FastAPI / Uvicorn :8000)                          │
│                                                                         │
│  • Lifespan & Hardware Safety Guard    • Background Telemetry Engine    │
│  • REST Endpoints (/api/*)             • Static Local Web Dashboard     │
└───────────────────────────────────▲─────────────────────────────────────┘
                                    │
                                    │ HTTP / JSON Polling (30s)
                                    ▼
                      ┌───────────────────────────┐
                      │    Local Web Dashboard    │
                      │  (Browser on :8000/ or /) │
                      └───────────────────────────┘
```

### Component Roles
1. **RTL-SDR Blog V4:** Physical radio tuner. Receives RF signals across 890–960 MHz (GSM-900 / DCS-1800).
2. **SDRManager (`sdr_manager.py`):** Process supervisor enforcing the **Single-SDR Invariant**. Guarantees that at most **one** SDR-consuming child process (`scan-and-livemon.py`, `grgsm_livemon_headless`, or `rtl_power`) accesses the USB bus at any moment.
3. **IMSI Pipeline:** 
   - `scan-and-livemon.py`: Scans GSM downlink frequencies, selects the strongest base station, and attaches `grgsm_livemon_headless`.
   - `simple_IMSI-catcher.py`: Binds UDP port `4733`, decodes GSMTAP Layer 3 packets into IMSI/TMSI identities, and logs records to SQLite.
4. **GSM Node (`gsm_node.py`):** Runs `rtl_power` to scan uplink spectrum (890–915 MHz), detects energy spikes, logs bursts to SQLite, and publishes events to Mosquitto MQTT (`skytracker/gsm`).
5. **SQLite Database (`skytracker_imsis.db`):** Central datastore configured with WAL (Write-Ahead Logging) and a 5-second busy timeout to allow non-blocking concurrent reads and writes.
6. **Mosquitto MQTT Broker:** Listens on port `1883` for local publish/subscribe event distribution.
7. **FastAPI Server (`api.py`):** Serves control endpoints, executes background telemetry aggregation every 10 seconds, and serves the offline dashboard.
8. **Web Dashboard (`web_dashboard/`):** A client-side UI with zero external CDN dependencies, providing live status badges, metric cards, identity tables, RF burst monitors, and Leaflet maps.

---

## 3. Hardware Setup

### Physical Requirements
1. **Raspberry Pi 4 Model B:** Rev 1.2 or 1.5, 4 GB or 8 GB RAM recommended.
2. **Power Supply:** Official Raspberry Pi 5.1V / 3.0A USB-C power supply. *Insufficient voltage causes USB bus drops.*
3. **SDR Dongle:** Exactly **ONE** RTL-SDR Blog V4.
4. **USB Port:** Plug the SDR into a **blue USB 3.0 port** on the Raspberry Pi.
5. **Antenna:** GSM-compatible antenna (dipole tuned to 900 MHz or telescopic extended to ~8 cm) connected to the SMA port of the dongle.
6. **Network:** Wi-Fi connection or Ethernet cable connecting the Pi to your local network.

---

### Hardware Verification Commands

Run the following commands on the Raspberry Pi terminal or via SSH (`ssh arun@<pi-ip>`):

#### 1. Check USB Bus Detection
```bash
lsusb
```
* **What it does:** Lists all USB devices enumerated by the Linux kernel.
* **Expected Result:** A device with ID `0bda:2838` (Realtek Semiconductor Corp. RTL2838UHIDIR):
  ```text
  Bus 001 Device 003: ID 0bda:2838 Realtek Semiconductor Corp. RTL2838UHIDIR
  ```
* **Failure Indication:** No `0bda:2838` entry is shown.
* **What to check:** Re-seat the dongle in the USB 3.0 port; test another USB port; check `dmesg -T` for USB overcurrent or enumeration faults.

#### 2. Verify Tuner & Sample Rate
```bash
rtl_test -t
```
* **What it does:** Opens the RTL-SDR device, queries the EEPROM, initializes the tuner chip, and verifies sample delivery.
* **Expected Result:**
  ```text
  Found 1 device(s):
    0:  RTLSDRBlog, Blog V4, SN: 00000001
  Using device 0: Generic RTL2832U OEM
  Found Rafael Micro R828D tuner
  Supported gain values (29): ...
  Sampling at 2048000 S/s.
  ```
  *(Press `Ctrl+C` after 3–5 seconds to exit).*
* **Failure Indication:** `No supported devices found` or `usb_claim_interface error -6` / `Device or resource busy`.
* **What to check:** If busy, an active SkyTracker process is holding the radio. Run `bash /home/arun/sky-tracker/skytracker_onboard/reset_sdr.sh` to release it.

#### 3. Verify Power & Voltage Stability
```bash
vcgencmd get_throttled
```
* **What it does:** Reads the hardware power management register from the VideoCore firmware.
* **Expected Result:**
  ```text
  throttled=0x0
  ```
* **Failure Indication:** Any non-zero value (e.g., `0x50000`, `0x50005`, `0x1`).
  - Bit 0 (`0x1`): Under-voltage detected right now.
  - Bit 16 (`0x10000`): Under-voltage has occurred since boot.
* **What to check:** The power supply is inadequate or the USB-C cable has excessive resistance. Replace the power supply with an official 5.1V 3A unit.

#### 4. Verify Thermal Headroom
```bash
vcgencmd measure_temp
```
* **What it does:** Reads the on-die SoC thermal sensor.
* **Expected Result:** Between `40.0'C` and `68.0'C` during SDR operations:
  ```text
  temp=45.2'C
  ```
* **Failure Indication:** Temperatures exceeding `80.0'C` (throttling begins at 80°C; thermal shutdown at 85°C).
* **What to check:** Ensure heatsinks are mounted on the BCM2711 SoC and the enclosure has ventilation.

---

## 4. First-Time Startup

SkyTracker supports two startup paradigms:
- **Managed Systemd Mode (Production/Daemon):** Configured to automatically boot on system power-up.
- **Interactive Script Mode (Testing/Debugging):** Run manually in a terminal to monitor live standard output.

---

### Method A: Managed Systemd Service (Recommended)

When installed via `install_systemd.sh`, the systemd service manages the API process lifecycle.

#### 1. Verify Service Status
```bash
sudo systemctl status skytracker-api.service --no-pager
```
* **Expected Output:**
  ```text
  ● skytracker-api.service - SkyTracker Central API & SDR Orchestrator
       Loaded: loaded (/etc/systemd/system/skytracker-api.service; enabled; preset: enabled)
       Active: active (running)
  ```

#### 2. Manage the Service
* **Stop SkyTracker:**
  ```bash
  sudo systemctl stop skytracker-api.service
  ```
* **Start SkyTracker:**
  ```bash
  sudo systemctl start skytracker-api.service
  ```
* **Restart SkyTracker:**
  ```bash
  sudo systemctl restart skytracker-api.service
  ```
* **View Live Daemon Logs:**
  ```bash
  journalctl -u skytracker-api.service -f
  ```

#### 3. Verify Mosquitto MQTT Broker
Mosquitto is required for the GSM spectrum node:
```bash
sudo systemctl status mosquitto.service --no-pager
```
If not active:
```bash
sudo systemctl restart mosquitto.service
```

---

### Method B: Interactive Script Startup (`start.sh`)

If systemd is stopped and an operator wants to run SkyTracker interactively:

#### 1. Ensure systemd service is stopped
```bash
sudo systemctl stop skytracker-api.service
```

#### 2. Run the root launcher
```bash
cd /home/arun/sky-tracker
./start.sh
```

#### What `start.sh` does automatically:
1. Resets any lingering radio sockets via `reset_sdr.sh`.
2. Activates the Python virtual environment (`skytracker_onboard/venv`).
3. Launches `api.py` on port `8000` in the background, logging to `skytracker_onboard/logs/api.log`.
4. Polls `http://127.0.0.1:8000/api/health` until the API reports `Ready!`.
5. Sends an initial `POST /api/start` request to boot the default SDR pipeline.
6. Streams live log entries from `skytracker_onboard/logs/scan_livemon.log`.
7. **Clean Exit:** Pressing `Ctrl+C` activates a trap that gracefully terminates all child processes (`grgsm_scanner`, `grgsm_livemon_headless`, `simple_IMSI-catcher.py`, `gsm_node.py`), frees TCP port 8000, and restores terminal settings.

---

## 5. Preflight Checklist

Before starting any manual testing session, walk through this 8-step preflight checklist:

```text
================================================================================
                    SKYTRACKER OPERATIONAL PREFLIGHT CHECKLIST
================================================================================
[ ] 1. Network:        Pi is reachable via SSH or local console.
[ ] 2. Hardware:       RTL-SDR Blog V4 detected (lsusb: 0bda:2838).
[ ] 3. Power/Thermal:  throttled=0x0 and temp < 70'C.
[ ] 4. Services:       mosquitto.service is active.
[ ] 5. API Service:    skytracker-api.service is active (or started via start.sh).
[ ] 6. API Liveness:   curl -s http://127.0.0.1:8000/api/health returns {"status":"ok"}.
[ ] 7. Clean State:    No orphan SDR processes running (pgrep grgsm | rtl).
[ ] 8. Database:       SQLite database is healthy (integrity_check passes).
================================================================================
```

### Preflight One-Liner Script
Run this single verification command:
```bash
python3 -c "
import urllib.request, json, subprocess
try:
    with urllib.request.urlopen('http://127.0.0.1:8000/api/health') as r:
        print('[✓] API Health:', json.loads(r.read().decode()))
    with urllib.request.urlopen('http://127.0.0.1:8000/api/status') as r:
        print('[✓] SDR Status:', json.loads(r.read().decode()))
    t = subprocess.check_output(['vcgencmd', 'measure_temp']).decode().strip()
    p = subprocess.check_output(['vcgencmd', 'get_throttled']).decode().strip()
    print(f'[✓] Hardware Health: {t}, {p}')
except Exception as e:
    print('[!] Preflight Failed:', e)
"
```

---

## 6. Web Dashboard Manual Testing

### Accessing the Dashboard
Open a browser on any device connected to the same network:
* **From Raspberry Pi desktop:** `http://127.0.0.1:8000/` or `http://localhost:8000/`
* **From a remote laptop/phone:** `http://<pi-ip-address>:8000/` (e.g. `http://10.22.84.181:8000/`)

---

### Dashboard Layout & Controls

```text
┌─────────────────────────┬────────────────────────────────────────────────────────┐
│ SkyTracker              │ Captured Signals                                       │
│ IMSI Telemetry Node     │ ┌───────────────┐ ┌───────────────┐ ┌────────────────┐ │
│                         │ │ Total Caught  │ │ Unique IMSIs  │ │ Unique TMSIs   │ │
│ TRACKING CONTROLS       │ │       0       │ │       0       │ │       0        │ │
│ ┌─────────────────────┐ │ └───────────────┘ └───────────────┘ └────────────────┘ │
│ │ 📶 Catch IMSIs      │ │                                                        │
│ ├─────────────────────┤ │ ┌────────────────────────────────────────────────────┐ │
│ │ 📊 GSM Node         │ │ │ Timestamp | Subscriber ID | MCC | MNC | Op | Brand │ │
│ ├─────────────────────┤ │ ├────────────────────────────────────────────────────┤ │
│ │ ⏹ Stop All          │ │ │ Waiting for data...                                │ │
│ ├─────────────────────┤ │ └────────────────────────────────────────────────────┘ │
│ │ 🔄 Update Codes     │ │                                                        │
│ ├─────────────────────┤ │ Local RF Activity (Bursts)                             │
│ │ 🗺️ Open RF Map      │ │ ┌────────────────────────────────────────────────────┐ │
│ └─────────────────────┘ │ │ Waiting for RF scans...                            │ │
│                         │ └────────────────────────────────────────────────────┘ │
│ SYSTEM STATUS           │                                                        │
│ • gsm_node:    stopped  │                                                        │
│ • scan_livemon:stopped  │                                                        │
│ • imsi_catcher:stopped  │                                                        │
│ API: Connected          │                                                        │
└─────────────────────────┴────────────────────────────────────────────────────────┘
```

---

### Feature Test Procedures

#### Test 6.1: Connection Indicator & Heartbeat Polling
* **Action:** Observe the lower-left sidebar status area.
* **Expected Result:**
  - `API Connection: Connected` in green.
  - Process badges reflect actual backend state (`running` in blue/green or `stopped` in gray).
  - Background polling occurs automatically every 30 seconds via `GET /api/refresh`.
* **Failure Indication:**
  - `API Connection: Disconnected` in red.
  - Process badges display `Unknown`.
  - Check if `skytracker-api.service` is running on port 8000.

---

#### Test 6.2: IMSI Catcher Mode
* **Action:** Click the **"Catch IMSIs"** button (`#btn-start-imsi`).
* **Expected Result:**
  1. Button temporarily disables to prevent duplicate clicks.
  2. A green toast notification appears: `SkyTracker IMSI Pipeline started (Scanner & Catcher active)`.
  3. Status badges update:
     - `scan_livemon`: **running**
     - `imsi_catcher`: **running**
     - `gsm_node`: **stopped**
  4. The RTL-SDR tunes to 900 MHz to scan for local broadcast control channels (BCCH).
  5. When downlink packets arrive, the **"Captured Signals"** table populates with:
     - Timestamp
     - Subscriber ID (IMSI or `TMSI: 0x...`)
     - Mobile Country Code (MCC)
     - Mobile Network Code (MNC)
     - Operator & Brand
  6. Metric cards (`Total Caught`, `Unique IMSIs`, `Unique TMSIs`) increment.
* **Failure Indication:**
  - Red toast notification: `Error: Failed to start IMSI mode`.
  - Check `/home/arun/sky-tracker/skytracker_onboard/logs/scan_livemon.log`.

---

#### Test 6.3: GSM Node Mode (Spectrum Sweeping Preemption)
* **Action:** While IMSI mode is running, click the **"GSM Node"** button (`#btn-start-node`).
* **Expected Result:**
  1. SDRManager preempts the IMSI pipeline: terminates `scan-and-livemon.py` and `simple_IMSI-catcher.py` cleanly.
  2. The SDR lock is transferred to `gsm_node.py`.
  3. A green toast notification appears: `GSM Node started (Spectrum sweeping active)`.
  4. Status badges update:
     - `gsm_node`: **running**
     - `scan_livemon`: **stopped**
     - `imsi_catcher`: **stopped**
  5. The **"Local RF Activity (Bursts)"** feed displays periodic energy spikes:
     - `Signal Burst @ 895.0 MHz`
     - `-52.4 dBm`
* **Failure Indication:**
  - Red toast notification: `Node failed to start`.
  - SDR process contention (`Device or resource busy`). Verify `reset_sdr.sh` was executed.

---

#### Test 6.4: Stop All Tracking
* **Action:** Click the **"Stop All"** button (`#btn-stop`).
* **Expected Result:**
  1. A green toast appears: `Tracking process stopped`.
  2. All process status badges turn to **stopped**.
  3. Hardware lock is released (`sdr_locked: false`).
  4. `pgrep` verifies no child SDR processes remain running.
* **Failure Indication:**
  - Red toast: `Failed to stop tracking`.

---

#### Test 6.5: Offline RF Map Modal
* **Action:** Click the **"Open RF Map"** button (`#btn-map`).
* **Expected Result:**
  1. The map modal slides open displaying the Leaflet RF Observation Locator.
  2. Local Leaflet assets (`/vendor/leaflet/leaflet.css`, `/vendor/leaflet/leaflet.js`, markers) render immediately without requesting external CDNs.
  3. If offline (no internet), the yellow banner appears:
     `⚠️ Field Mode (Offline): Map tiles unavailable without internet. RF observation coordinates and subscriber markers remain active.`
  4. Observation markers appear on the map clustered by Cell ID. Clicking a marker displays a popup with Cell ID, LAC, MCC/MNC, and the list of observed subscribers.
  5. Click the **"&times;"** close button (`#btn-close-map`) to close the modal.
* **Failure Indication:**
  - Modal stays hidden or throws JavaScript errors (`L is not defined`). Check that static vendor files exist in `web_dashboard/vendor/leaflet/`.

---

#### Test 6.6: Carrier Code Update
* **Action:** Click the **"Update Codes"** button (`#btn-update`).
* **Expected Result:**
  - A green toast appears: `Update task triggered`.
  - Backend initiates an asynchronous scrape of Wikipedia MCC/MNC codes into `mcc_codes.json`.
  - *(Note: Requires an active internet connection. If offline, the background task logs an error without affecting the main API).*
* **Failure Indication:**
  - Red toast: `Failed to trigger update`.

---

## 7. API Manual Testing

The SkyTracker REST API runs on port `8000`. All requests can be tested from the terminal using `curl`.

---

### Endpoint Reference Table

| Method | Path | Legacy Alias | Description | Parameters |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | `/health` | API liveness check | None |
| `GET` | `/api/ping` | — | Latency ping/pong check | None |
| `GET` | `/api/debug` | — | Route prefix and mount point confirmation | None |
| `GET` | `/api/status` | `/status` | State machine mode and process status | None |
| `POST`| `/api/start/imsi`| — | Start IMSI catching pipeline | None |
| `POST`| `/api/start/node`| — | Start GSM spectrum sweeping node | None |
| `POST`| `/api/start` | `/start` | Default start endpoint (aliases IMSI mode) | None |
| `POST`| `/api/stop` | `/stop` | Stop all active SDR tracking processes | None |
| `GET` | `/api/data/imsis`| `/data/imsis`| Fetch recent subscriber observations | `limit` (int, default=100) |
| `GET` | `/api/data/bursts`|`/data/bursts`| Fetch recent RF energy bursts | `limit` (int, default=10) |
| `GET` | `/api/refresh` | — | Ultra-fast cached telemetry snapshot | None |
| `POST`| `/api/update-codes`|`/update-codes`| Asynchronously update MCC/MNC codes | None |
| `GET` | `/api/logs` | — | Read trailing lines of per-process SDR logs | `lines` (int, default=50) |
| `GET` | `/favicon.ico` | — | Inline SVG application favicon | None |
| `GET` | `/` | — | Serve web dashboard `index.html` | None |
| `GET` | `/{path}` | — | Serve static files (`style.css`, `script.js`, vendor) | `path` (str) |

---

### Step-by-Step API Curl Verification

#### 1. `GET /api/health`
```bash
curl -s http://127.0.0.1:8000/api/health
```
* **Expected Response (HTTP 200):**
  ```json
  {"status":"ok","api":"active"}
  ```

#### 2. `GET /api/ping`
```bash
curl -s http://127.0.0.1:8000/api/ping
```
* **Expected Response (HTTP 200):**
  ```json
  {"ping":"pong"}
  ```

#### 3. `GET /api/debug`
```bash
curl -s http://127.0.0.1:8000/api/debug
```
* **Expected Response (HTTP 200):**
  ```json
  {"status":"alive","prefix":"/api","mount_point":"/home/arun/sky-tracker/web_dashboard"}
  ```

#### 4. `GET /api/status`
```bash
curl -s http://127.0.0.1:8000/api/status
```
* **Expected Response (HTTP 200, when Idle):**
  ```json
  {
    "status": {
      "scan_livemon": "stopped",
      "imsi_catcher": "stopped",
      "gsm_node": "stopped"
    },
    "mode": "IDLE",
    "sdr_locked": false
  }
  ```

#### 5. `POST /api/start/imsi`
```bash
curl -s -X POST http://127.0.0.1:8000/api/start/imsi
```
* **Expected Response (HTTP 200):**
  ```json
  {
    "message": "SkyTracker IMSI Pipeline started (Scanner & Catcher active)",
    "mode": "IMSI_PIPELINE"
  }
  ```
* **Failure Response (HTTP 500):**
  ```json
  {"detail":"IMSI Catcher failed to start. Port may be occupied."}
  ```

#### 6. `POST /api/start/node`
```bash
curl -s -X POST http://127.0.0.1:8000/api/start/node
```
* **Expected Response (HTTP 200):**
  ```json
  {
    "message": "GSM Node started (Spectrum sweeping active)",
    "mode": "SPECTRUM_SWEEPING"
  }
  ```

#### 7. `POST /api/stop`
```bash
curl -s -X POST http://127.0.0.1:8000/api/stop
```
* **Expected Response (HTTP 200):**
  ```json
  {"message":"All SDR tracking processes stopped cleanly."}
  ```

#### 8. `GET /api/data/imsis?limit=5`
```bash
curl -s "http://127.0.0.1:8000/api/data/imsis?limit=5"
```
* **Expected Response (HTTP 200):**
  ```json
  {
    "imsis": [
      {
        "stamp": "2026-10-05 14:15:30",
        "imsi": "404450123456789",
        "tmsi1": "0x1a2b3c4d",
        "tmsi2": "",
        "imsicountry": "India",
        "imsioperator": "Airtel",
        "imsibrand": "Airtel",
        "operator": "Airtel",
        "description": "Airtel",
        "mcc": 404,
        "mnc": 45,
        "lac": 1024,
        "cell": 5012
      }
    ],
    "metrics": {
      "total_observations": 1,
      "unique_imsis": 1,
      "unique_tmsis": 1,
      "total_bursts": 0
    }
  }
  ```

#### 9. `GET /api/data/bursts?limit=3`
```bash
curl -s "http://127.0.0.1:8000/api/data/bursts?limit=3"
```
* **Expected Response (HTTP 200):**
  ```json
  {
    "bursts": [
      {
        "id": 1,
        "timestamp": "2026-10-05T14:20:00.123456",
        "frequency": 895.2,
        "rssi": -48.5
      }
    ]
  }
  ```

#### 10. `GET /api/refresh`
```bash
curl -s http://127.0.0.1:8000/api/refresh
```
* **Expected Response (HTTP 200):**
  Returns the complete in-memory telemetry snapshot cached by the background loop:
  ```json
  {
    "status": {"scan_livemon":"stopped","imsi_catcher":"stopped","gsm_node":"stopped"},
    "mode": "IDLE",
    "sdr_locked": false,
    "imsis": [...],
    "bursts": [...],
    "metrics": {"total_observations":0,"unique_imsis":0,"unique_tmsis":0,"total_bursts":0}
  }
  ```

#### 11. `GET /api/logs?lines=10`
```bash
curl -s "http://127.0.0.1:8000/api/logs?lines=10"
```
* **Expected Response (HTTP 200):**
  ```json
  {
    "logs": [
      "[scan_livemon] [*] Starting primary scan [GSM900] (Gain: 34.0dB)...",
      "[scan_livemon] [*] Sweep complete. Found 1 active frequencies.",
      "[imsi_catcher] [*] Native UDP Listener bound to port 4733"
    ]
  }
  ```

#### 12. `POST /api/update-codes`
```bash
curl -s -X POST http://127.0.0.1:8000/api/update-codes
```
* **Expected Response (HTTP 200):**
  ```json
  {"message":"Update codes task started in background."}
  ```

---

## 8. Standalone Component Verification

An operator can test individual modules in isolation without running the full API server:

### 1. Manual Raw IQ Acquisition
```bash
rtl_sdr -f 900000000 -s 2048000 -n 204800 /tmp/test_capture.raw
ls -lh /tmp/test_capture.raw
rm -f /tmp/test_capture.raw
```
* **Expected:** Generates exactly `409,600` bytes of IQ data without buffer errors.

### 2. Manual Mosquitto MQTT Pub/Sub
Open two terminal windows:
* **Terminal 1 (Subscriber):**
  ```bash
  mosquitto_sub -h 127.0.0.1 -t "skytracker/#" -v
  ```
* **Terminal 2 (Publisher):**
  ```bash
  mosquitto_pub -h 127.0.0.1 -t "skytracker/gsm" -m '{"test": "ok", "rssi": -42.0}'
  ```
* **Expected:** Terminal 1 receives and prints the exact payload.

### 3. Nuclear SDR Reset Script
If a radio process locks up or exits abnormally:
```bash
bash /home/arun/sky-tracker/skytracker_onboard/reset_sdr.sh
```
* **What it does:** Sends `SIGKILL` to any orphan SDR processes (`grgsm_scanner`, `grgsm_livemon_headless`, `simple_IMSI-catcher.py`, `scan-and-livemon.py`, `gsm_node.py`, `rtl_power`, `rtl_sdr`), clears UDP ports `4720`, `4729`, `4733` via `fuser -k`, and resets the terminal using `stty sane`.

### 4. Running the Full Automated Regression Suite
Execute the 56-test regression suite directly on the Raspberry Pi:
```bash
cd /home/arun/sky-tracker
/home/arun/sky-tracker/skytracker_onboard/venv/bin/pytest -v tests/
```
* **Expected:** `56 passed, 0 failed` in under 35 seconds.

---

## 9. Troubleshooting & Recovery Procedures

### Issue 1: "Device or resource busy" (RTL-SDR Contention)
* **Symptom:** `scan-and-livemon.py` or `rtl_power` fails with `[Errno 16] Resource busy` or `usb_claim_interface error -6`.
* **Root Cause:** A previous SDR process was killed with `SIGKILL` without releasing the USB interface, or an unmanaged process is holding the radio.
* **Resolution:**
  ```bash
  bash /home/arun/sky-tracker/skytracker_onboard/reset_sdr.sh
  ```
  Verify with `lsusb` and `rtl_test -t`.

---

### Issue 2: UDP Port Collision (`Address already in use` on 4720 or 4733)
* **Symptom:** `simple_IMSI-catcher.py` fails on launch or `scan-and-livemon.py` logs `Port could not be reserved safely`.
* **Root Cause:** An old listener process is still bound to UDP port 4720 (livemon server) or UDP 4733 (catcher collector).
* **Resolution:**
  ```bash
  fuser -k 4720/udp
  fuser -k 4733/udp
  ```
  The built-in `safe_verify_or_clear_port()` function in `scan-and-livemon.py` handles this automatically for expected SkyTracker processes.

---

### Issue 3: SQLite Database Locked (`sqlite3.OperationalError: database is locked`)
* **Symptom:** API requests to `/api/data/imsis` return HTTP 500 with `database is locked`.
* **Root Cause:** SQLite connection opened without WAL mode or file locks stuck across threads.
* **Resolution:**
  Ensure the database has WAL mode enabled:
  ```bash
  sqlite3 /home/arun/sky-tracker/skytracker_onboard/skytracker_imsis.db "PRAGMA journal_mode=WAL; PRAGMA integrity_check;"
  ```
  Expected output:
  ```text
  wal
  ok
  ```

---

### Issue 4: Dashboard Map Shows "⚠️ Field Mode (Offline)" Banner
* **Symptom:** The map modal displays a yellow warning banner and map background is dark gray without street tiles.
* **Explanation:** This is **expected and intentional offline behavior**. In field operations without an upstream cellular/WAN uplink, CartoCDN map tiles cannot be fetched. However, Leaflet scripts, CSS, and subscriber observation markers remain fully functional and interactive.

---

### Issue 5: Under-Voltage Throttling
* **Symptom:** `vcgencmd get_throttled` returns `0x50000` or `0x50005`, or the SDR disconnects intermittently under heavy DSP load.
* **Root Cause:** The Raspberry Pi's 5V rail dropped below 4.63V due to an inadequate power adapter or thin USB cable.
* **Resolution:**
  1. Replace power supply with an official Raspberry Pi 15.3W USB-C supply (5.1V, 3.0A).
  2. Avoid powering external drives or displays directly from the Pi USB bus when the RTL-SDR is drawing power.
