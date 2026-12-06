#!/usr/bin/env bash
# ==============================================================================
# SkyTracker Startup Script
# Working-directory independent launcher (BUG-022)
# ==============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# Zero Buffering: ensure all python logs are streamed immediately
export PYTHONUNBUFFERED=1

# Resolve active Python interpreter
if [ -d "$SCRIPT_DIR/venv" ]; then
    PYTHON_EXEC="$SCRIPT_DIR/venv/bin/python3"
elif [ -d "$REPO_ROOT/venv" ]; then
    PYTHON_EXEC="$REPO_ROOT/venv/bin/python3"
elif [ -d "$REPO_ROOT/.venv" ]; then
    PYTHON_EXEC="$REPO_ROOT/.venv/bin/python3"
else
    PYTHON_EXEC="$(command -v python3)"
fi

# Log directory
LOG_DIR="$SCRIPT_DIR/logs"
mkdir -p "$LOG_DIR"
API_LOG="$LOG_DIR/api.log"
LOCK_FILE="$LOG_DIR/skytracker.pid"

# Truncate logs on fresh start
> "$API_LOG"
> "$LOG_DIR/scan_livemon.log"
> "$LOG_DIR/imsi_catcher.log"
> "$LOG_DIR/gsm_node.log"

# Clean any existing socket on port 8000 and reset SDR hardware
fuser -k 8000/tcp 2>/dev/null || true
if [ -f "$SCRIPT_DIR/reset_sdr.sh" ]; then
    bash "$SCRIPT_DIR/reset_sdr.sh" > /dev/null 2>&1 || true
fi

# Setup cleanup trap
cleanup() {
    echo ""
    echo "[*] Shutting down SkyTracker..."
    if [ -f "$LOCK_FILE" ]; then
        xargs kill < "$LOCK_FILE" 2>/dev/null || true
        rm -f "$LOCK_FILE"
    fi
    pkill -9 -f grgsm_scanner 2>/dev/null || true
    pkill -9 -f grgsm_livemon_headless 2>/dev/null || true
    pkill -9 -f scan-and-livemon.py 2>/dev/null || true
    pkill -9 -f simple_IMSI-catcher.py 2>/dev/null || true
    pkill -9 -f gsm_node.py 2>/dev/null || true

    fuser -k 8000/tcp 2>/dev/null || true
    stty sane 2>/dev/null || true
    echo "[*] SkyTracker shutdown complete."
    exit 0
}
trap cleanup SIGINT SIGTERM

# Start FastAPI server inside SCRIPT_DIR for reliable path resolution
(cd "$SCRIPT_DIR" && "$PYTHON_EXEC" "$SCRIPT_DIR/api.py" >> "$API_LOG" 2>&1) &
API_PID=$!
echo "$API_PID" > "$LOCK_FILE"

# Wait for the API to be ready
printf "[*] Starting API server"
READY=0
for i in $(seq 1 15); do
    if curl -sf http://127.0.0.1:8000/api/health > /dev/null 2>&1; then
        READY=1
        break
    fi
    printf "."
    sleep 1
done

if [ "$READY" -eq 1 ]; then
    echo " Ready!"
else
    echo " [!] API failed to start within timeout. Check $API_LOG"
    cleanup
fi

# Boot default SDR pipeline via API
echo "[*] Booting SDR processes..."
curl -sf -X POST http://127.0.0.1:8000/api/start > /dev/null 2>&1 || true

echo ""
echo "========================================================"
echo "    SkyTracker is now running!"
echo "    Dashboard:  http://127.0.0.1:8000/"
echo "========================================================"
echo ""
echo "[*] Live output below — scan_livemon.log:"
echo "--------"

touch "$LOG_DIR/scan_livemon.log"
tail -f "$LOG_DIR/scan_livemon.log" &
TAIL_PID=$!

wait "$API_PID"
