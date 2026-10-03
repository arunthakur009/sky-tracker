# SkyTracker Downlink Workflow

Welcome to the **SkyTracker Downlink** system. This system is designed to run efficiently on a Raspberry Pi, allowing you to interface with RTL-SDR hardware to capture GSM packet data, identify frequencies with heavy network traffic, and read IMSI / TMSI information.

Previously, these operations required multiple scripts and terminals. We have unified the deployment into a single REST API `api.py`.

## Features
- **One-Command Start**: Spin up `scan-and-livemon`, `simple_IMSI-catcher`, and `gsm_node` with a single API request.
- **Dependency Checks**: The API automatically checks for `grgsm_scanner`, `grgsm_livemon_headless`, `rtl_power`, and `mosquitto` at startup.
- **Zombie Process Cleaning**: Clean shutdown of `rtl_power` and `livemon` processes without leaving orphaned instances running.
- **SQLite Data Integrity**: Data is saved to `skytracker_imsis.db` and is easy to query.
- **Unified Endpoints**: Get IMSI catches or restart the node instantly using HTTP.

## Workflow File Structure

- `api.py`: The main FastAPI server that orchestrates everything. **THIS IS THE ONLY SCRIPT YOU NEED TO RUN MANUALLY**.
- `src/scan-and-livemon`: Scans RF frequencies for strong base stations and automatically starts `grgsm_livemon_headless` loopback instances starting at UDP port `4729`.
- `src/simple_IMSI-catcher.py`: Sniffs loopback packets (ports `4729-4740`), extracts IMSI and TMSI data from the GSMP headers, correlates them with MCC brands, and logs them to SQLite.
- `src/gsm_node.py`: Sweeps the 900MHz band to detect active transmission spikes. Posts the telemetry to a local Mosquitto MQTT broker on the `skytracker/gsm` topic.
- `src/update_codes.py`: Scrapes Wikipedia to update `mcc_codes.json` for mapping network IDs to carrier names.
- `skytracker_imsis.db`: SQLite database that holds historical IMSI catches (generated automatically upon start).

## Installation & Requirements

Ensure that you have all the required Linux SDR dependencies installed on the Pi:
```bash
sudo apt update
sudo apt install gr-gsm rtl-sdr mosquitto
```
Next, install the Python requirements:
```bash
pip install -r requirements.txt
```

## Running the API

Start up the unified API interface (`uvicorn` will run on port `8000`):

```bash
sudo python3 api.py
```
*(Running with `sudo` may be required if scapy needs raw packet sniffing for the IMSI catcher).*

## API Endpoints

Once running, you can connect from any web client or terminal to control the system. All canonical endpoints use the `/api/` prefix (legacy routes without `/api/` are maintained as backward-compatible aliases):

### 1. `GET /api/status` (Legacy alias: `GET /status`)
Check the SDR state machine and running process status.
```bash
curl http://localhost:8000/api/status
```
Response:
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

### 2. `POST /api/start` (Legacy alias: `POST /start`)
Kick off the default SDR workflow (IMSI tracking with tower hopping).
```bash
curl -X POST http://localhost:8000/api/start
```
*Note: Use `POST /api/start/imsi` for IMSI catching mode or `POST /api/start/node` for spectrum sweeping mode.*

### 3. `GET /api/data/imsis?limit=100` (Legacy alias: `GET /data/imsis`)
Get the latest 100 IMSI intercepts directly from SQLite.
```bash
curl http://localhost:8000/api/data/imsis?limit=100
```

### 4. `GET /api/data/bursts?limit=10` (Legacy alias: `GET /data/bursts`)
Get the latest RF power bursts detected by the node.
```bash
curl http://localhost:8000/api/data/bursts?limit=10
```

### 5. `POST /api/stop` (Legacy alias: `POST /stop`)
Gracefully kill all tracking processes and release SDR hardware locks.
```bash
curl -X POST http://localhost:8000/api/stop
```

### 6. `POST /api/update-codes` (Legacy alias: `POST /update-codes`)
Runs an asynchronous scrape to refresh Mobile Country Codes in `src/mcc_codes.json`.
```bash
curl -X POST http://localhost:8000/api/update-codes
```

### 7. `GET /api/logs?lines=50`
Return recent log entries across all background SDR processes.
```bash
curl http://localhost:8000/api/logs?lines=50
```

### 8. `GET /api/health` (Legacy alias: `GET /health`)
Simple API health check.
```bash
curl http://localhost:8000/api/health
```
