import os
import signal
import shutil
import sys
import asyncio
import subprocess
import contextlib
import logging
import uvicorn
import aiosqlite
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from typing import List, Dict, Any


# ---- Suppress noisy /api/refresh access logs ----
class RefreshLogFilter(logging.Filter):
    """Filters out access log entries for the /api/refresh polling endpoint."""
    def filter(self, record):
        msg = record.getMessage()
        if '/api/refresh' in msg:
            return False
        return True

@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    print("Starting SkyTracker API...")
    database.init_db(DB_FILE)
    # Start background telemetry engine to decouple DB from HTTP UI
    asyncio.create_task(update_telemetry_loop())
    try:
        check_dependencies()
    except RuntimeError as e:
        print(f"WARNING: {e}")
    yield
    # Cleanup on shutdown: ensure all SDR hardware locks are released
    print("Shutting down SkyTracker API...")
    await sdr_manager.stop_all()

app = FastAPI(title="SkyTracker Unified Downlink API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DASHBOARD_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'web_dashboard'))

import database
from sdr_manager import SDRManager, SDRMode

DB_FILE = database.DB_FILE
PYTHON_PATH = sys.executable
UPDATE_SCRIPT = os.path.abspath(os.path.join(os.path.dirname(__file__), "src", "update_codes.py"))
sdr_manager = SDRManager()

SDR_LOG_DIR = os.path.join(os.path.dirname(__file__), "logs")
os.makedirs(SDR_LOG_DIR, exist_ok=True)

# UI Telemetry Cache (Updated in background to save CPU)
telemetry_data = {
    "status": {},
    "mode": "IDLE",
    "sdr_locked": False,
    "imsis": [],
    "bursts": [],
    "metrics": {
        "total_observations": 0,
        "unique_imsis": 0,
        "unique_tmsis": 0,
        "total_bursts": 0,
    }
}

def format_observation_record(row: dict) -> dict:
    """Format and normalize observation records to maintain a robust frontend/backend contract (BUG-004)."""
    imsioperator = row.get("imsioperator") or row.get("operator") or ""
    imsibrand = row.get("imsibrand") or row.get("description") or ""
    rec = {
        "stamp": str(row.get("stamp") or ""),
        "imsi": row.get("imsi"),
        "tmsi1": row.get("tmsi1"),
        "tmsi2": row.get("tmsi2"),
        "imsicountry": row.get("imsicountry") or "",
        "imsioperator": imsioperator,
        "imsibrand": imsibrand,
        "operator": imsioperator,       # Backward-compatible contract alias
        "description": imsibrand,       # Backward-compatible contract alias
        "mcc": row.get("mcc"),
        "mnc": row.get("mnc"),
        "lac": row.get("lac"),
        "cell": row.get("cell"),
    }
    if "id" in row and row["id"] is not None:
        rec["id"] = row["id"]
    elif "rowid" in row and row["rowid"] is not None:
        rec["id"] = row["rowid"]
    for coord in ("lat", "latitude", "lon", "lng", "longitude"):
        if coord in row and row[coord] is not None:
            rec[coord] = row[coord]
    return rec

async def update_telemetry_loop():
    """Background task to fetch data from DB safely without freezing the SDR."""
    while True:
        try:
            # 1. Update Process Status & Mode
            mgr_status = sdr_manager.get_status()
            telemetry_data["status"] = mgr_status["processes"]
            telemetry_data["mode"] = mgr_status["mode"]
            telemetry_data["sdr_locked"] = mgr_status["sdr_locked"]

            # 2. Fetch DB Data (latest observations, RF bursts, and aggregate metrics)
            if os.path.exists(DB_FILE):
                db = await database.get_async_connection(DB_FILE)
                try:
                    cursor = await db.execute("SELECT rowid AS id, * FROM observations ORDER BY stamp DESC LIMIT 500")
                    telemetry_data["imsis"] = [format_observation_record(dict(row)) for row in await cursor.fetchall()]
                    
                    try:
                        cursor = await db.execute("SELECT * FROM rf_bursts ORDER BY timestamp DESC LIMIT 5")
                        telemetry_data["bursts"] = [dict(row) for row in await cursor.fetchall()]
                    except Exception:
                        pass

                    # Aggregate counts for UI metrics (BUG-011)
                    try:
                        telemetry_data["metrics"] = await database.get_async_aggregate_metrics(db)
                    except Exception as me:
                        print(f"Metrics query error: {me}")
                finally:
                    await db.close()
        except Exception as e:
            print(f"Telemetry loop error: {e}")
        
        await asyncio.sleep(10) # Fixed 10s database query frequency

def check_dependencies():
    """Verify that required system tools are installed."""
    missing = []
    tools = ['grgsm_scanner', 'grgsm_livemon_headless', 'rtl_power', 'mosquitto']
    for tool in tools:
        if shutil.which(tool) is None:
            missing.append(tool)
    if missing:
        raise RuntimeError(f"Missing required system dependencies: {', '.join(missing)}")
    print("All dependencies are successfully verified.")


@app.get("/api/status")
async def get_status():
    """Check the status of the SDR tracking processes and state machine."""
    mgr_status = sdr_manager.get_status()
    return {
        "status": mgr_status["processes"],
        "mode": mgr_status["mode"],
        "sdr_locked": mgr_status["sdr_locked"]
    }

@app.post("/api/start/imsi")
async def start_imsi_tracking():
    """Start IMSI Catching mode with dynamic tower hopping."""
    try:
        res = await sdr_manager.start_imsi_pipeline(db_path=DB_FILE, rotate=True)
        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/start/node")
async def start_node_tracking():
    """Start GSM Node mode (spectrum sweeping)."""
    try:
        res = await sdr_manager.start_spectrum_node()
        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Node failed to start: {e}")

@app.post("/api/start")
async def start_tracking():
    """Default start behavior (IMSI tracking)."""
    return await start_imsi_tracking()

@app.post("/api/stop")
async def stop_tracking():
    """Stop all tracking processes cleanly."""
    await sdr_manager.stop_all()
    return {"message": "All SDR tracking processes stopped cleanly."}

@app.get("/api/data/imsis")
async def get_imsis(limit: int = 500):
    """Retrieve the latest observations caught and database aggregate metrics (BUG-011)."""
    if not os.path.exists(DB_FILE):
        return {"imsis": [], "metrics": {"total_observations": 0, "unique_imsis": 0, "unique_tmsis": 0, "total_bursts": 0}}

    try:
        db = await database.get_async_connection(DB_FILE)
        try:
            if limit and limit > 0:
                cursor = await db.execute("SELECT rowid AS id, * FROM observations ORDER BY stamp DESC LIMIT ?", (limit,))
            else:
                cursor = await db.execute("SELECT rowid AS id, * FROM observations ORDER BY stamp DESC")
            rows = await cursor.fetchall()
            metrics = await database.get_async_aggregate_metrics(db)
            return {
                "imsis": [format_observation_record(dict(row)) for row in rows],
                "metrics": metrics
            }
        finally:
            await db.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/data/bursts")
async def get_bursts(limit: int = 10):
    """Retrieve the latest RF energy bursts detected by the GSM node."""
    if not os.path.exists(DB_FILE):
        return {"bursts": []}

    try:
        db = await database.get_async_connection(DB_FILE)
        try:
            cursor = await db.execute("SELECT * FROM rf_bursts ORDER BY timestamp DESC LIMIT ?", (limit,))
            rows = await cursor.fetchall()
            return {"bursts": [dict(row) for row in rows]}
        finally:
            await db.close()
    except Exception as e:
        if "no such table" in str(e).lower():
            return {"bursts": []}
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/refresh")
async def get_refresh():
    """Ultra-fast endpoint serving the background-cached telemetry snapshot."""
    return telemetry_data

@app.post("/api/update-codes")
async def update_mcc_codes(background_tasks: BackgroundTasks):
    """Trigger an asynchronous update of MCC/MNC codes."""
    def run_update():
        if os.path.exists(UPDATE_SCRIPT):
            print(f"[*] Running carrier codes updater: {UPDATE_SCRIPT}")
            res = subprocess.run([PYTHON_PATH, UPDATE_SCRIPT], capture_output=True, text=True)
            if res.returncode != 0:
                print(f"[!] Update codes failed: {res.stderr}")
            else:
                print(f"[*] Update codes succeeded: {res.stdout.strip()}")
        else:
            print(f"[!] Update script not found: {UPDATE_SCRIPT}")
    background_tasks.add_task(run_update)
    return {"message": "Update codes task started in background."}

@app.get("/api/logs")
async def get_sdr_logs(lines: int = 50):
    """Return the last N lines across all per-process SDR log files."""
    all_logs = []
    for name in ["scan_livemon", "imsi_catcher", "gsm_node"]:
        log_path = os.path.join(SDR_LOG_DIR, f"{name}.log")
        if os.path.exists(log_path):
            try:
                with open(log_path, "r") as f:
                    all_logs.extend([f"[{name}] {l.rstrip()}" for l in f.readlines()])
            except Exception:
                continue
    return {"logs": all_logs[-lines:]}

@app.get("/api/debug")
async def debug():
    """Diagnostic route to confirm API is handling /api/ prefix."""
    return {
        "status": "alive",
        "prefix": "/api",
        "mount_point": DASHBOARD_DIR
    }

@app.get("/api/health")
async def health():
    """Simple API health check."""
    return {"status": "ok", "api": "active"}

@app.get("/api/ping")
async def ping():
    """Simple health check for the API."""
    return {"ping": "pong"}

# ---- Inline SVG Favicon (no external file needed) ----
FAVICON_SVG = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <circle cx="50" cy="50" r="45" fill="#1e1e1e" stroke="#4a90e2" stroke-width="3"/>
  <path d="M50 15 L50 50 L75 60" stroke="#4a90e2" stroke-width="4" fill="none" stroke-linecap="round"/>
  <circle cx="50" cy="50" r="5" fill="#e74c3c"/>
  <circle cx="50" cy="25" r="3" fill="#4a90e2" opacity="0.6"/>
  <circle cx="72" cy="38" r="3" fill="#4a90e2" opacity="0.6"/>
  <circle cx="72" cy="62" r="3" fill="#4a90e2" opacity="0.6"/>
  <circle cx="50" cy="75" r="3" fill="#4a90e2" opacity="0.6"/>
  <circle cx="28" cy="62" r="3" fill="#4a90e2" opacity="0.6"/>
  <circle cx="28" cy="38" r="3" fill="#4a90e2" opacity="0.6"/>
</svg>'''

@app.get("/favicon.ico")
async def favicon():
    return Response(content=FAVICON_SVG, media_type="image/svg+xml")

# ---- Backward-compatible legacy route aliases (BUG-006) ----
@app.get("/status")
async def get_status_legacy():
    return await get_status()

@app.post("/start")
async def start_tracking_legacy():
    return await start_tracking()

@app.post("/stop")
async def stop_tracking_legacy():
    return await stop_tracking()

@app.get("/data/imsis")
async def get_imsis_legacy(limit: int = 500):
    return await get_imsis(limit=limit)

@app.get("/data/bursts")
async def get_bursts_legacy(limit: int = 10):
    return await get_bursts(limit=limit)

@app.post("/update-codes")
async def update_mcc_codes_legacy(background_tasks: BackgroundTasks):
    return await update_mcc_codes(background_tasks=background_tasks)

@app.get("/health")
async def health_legacy():
    return await health()

if os.path.exists(DASHBOARD_DIR):
    NO_CACHE_HEADERS = {
        "Cache-Control": "no-cache, no-store, must-revalidate",
        "Pragma": "no-cache",
        "Expires": "0"
    }

    @app.get("/")
    async def serve_dashboard():
        return FileResponse(os.path.join(DASHBOARD_DIR, "index.html"), headers=NO_CACHE_HEADERS)

    @app.get("/{path:path}")
    async def serve_static(path: str):
        # Prevent accessing API routes via this handler
        if path.startswith("api/"):
            raise HTTPException(status_code=404)
            
        file_path = os.path.join(DASHBOARD_DIR, path)
        if os.path.exists(file_path) and os.path.isfile(file_path):
            return FileResponse(file_path, headers=NO_CACHE_HEADERS)
            
        # Fallback to index for SPA-like behavior or just 404
        raise HTTPException(status_code=404)
else:
    print(f"Warning: Dashboard directory not found at {DASHBOARD_DIR}")

if __name__ == "__main__":
    # Apply the log filter to suppress /api/refresh spam
    logging.getLogger("uvicorn.access").addFilter(RefreshLogFilter())
    uvicorn.run(app, host="0.0.0.0", port=8000)
