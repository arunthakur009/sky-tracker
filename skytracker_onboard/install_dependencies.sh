#!/usr/bin/env bash
# ==============================================================================
# SkyTracker — Environment & Dependency Installation Script
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${SCRIPT_DIR}/venv"

echo "========================================================"
echo "    SkyTracker — System & Python Environment Setup"
echo "========================================================"

# 1. Verify required system binaries
echo "[*] Checking system SDR and broker dependencies..."
MISSING_PKGS=()
for cmd in rtl_test rtl_power rtl_fm grgsm_scanner grgsm_livemon_headless mosquitto; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        MISSING_PKGS+=("$cmd")
    fi
done

if [ ${#MISSING_PKGS[@]} -gt 0 ]; then
    echo "[!] Warning: The following system tools are missing: ${MISSING_PKGS[*]}"
    echo "    On Debian/Ubuntu / Raspberry Pi OS, install them with:"
    echo "    sudo apt update && sudo apt install -y rtl-sdr gr-gsm mosquitto librtlsdr-dev python3-venv python3-pip"
else
    echo "[+] All required system SDR binaries and Mosquitto broker are present."
fi

# 2. Check Python version
PYTHON_BIN="$(command -v python3 || true)"
if [ -z "$PYTHON_BIN" ]; then
    echo "[-] Error: python3 is not installed."
    exit 1
fi
echo "[+] Detected Python: $($PYTHON_BIN --version)"

# 3. Virtual Environment Setup with system site-packages
# NOTE: --system-site-packages is essential so GNU Radio & gr-gsm C++ bindings
# provided by apt can be imported inside the virtualenv.
echo "[*] Configuring virtual environment at: ${VENV_DIR}"
if [ -d "${VENV_DIR}" ]; then
    # Verify if existing venv matches current system python
    if ! "${VENV_DIR}/bin/python3" -c "import sys; exit(0 if sys.version_info[:2] == ($(python3 -c 'import sys; print(sys.version_info[0], sys.version_info[1])' | tr ' ' ',')) else 1)" 2>/dev/null; then
        echo "[!] Existing venv python mismatch. Recreating venv..."
        rm -rf "${VENV_DIR}"
        "$PYTHON_BIN" -m venv --system-site-packages "${VENV_DIR}"
    else
        echo "[+] Existing venv is compatible."
    fi
else
    "$PYTHON_BIN" -m venv --system-site-packages "${VENV_DIR}"
fi

# Ensure pip is up-to-date within venv
echo "[*] Installing/updating Python dependencies..."
"${VENV_DIR}/bin/python3" -m pip install --upgrade pip
"${VENV_DIR}/bin/python3" -m pip install -r "${SCRIPT_DIR}/requirements.txt"

# 4. Verify all critical imports inside the virtual environment
echo "[*] Verifying critical module imports in venv..."
"${VENV_DIR}/bin/python3" -c "
import sys
required_modules = [
    'fastapi', 'uvicorn', 'aiosqlite', 'scapy',
    'paho.mqtt.client', 'bs4', 'gnuradio', 'gnuradio.gsm', 'osmosdr'
]
failed = []
for mod in required_modules:
    try:
        __import__(mod)
        print(f'  [OK] {mod}')
    except ImportError as e:
        print(f'  [FAIL] {mod}: {e}')
        failed.append(mod)

if failed:
    print(f'[-] Import verification failed for: {failed}', file=sys.stderr)
    sys.exit(1)
else:
    print('[+] All critical modules successfully verified!')
"

echo "========================================================"
echo "    SkyTracker environment setup complete!"
echo "========================================================"
