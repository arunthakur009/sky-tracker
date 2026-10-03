#!/usr/bin/env bash
# ==============================================================================
# SkyTracker Systemd Service Installer
# ==============================================================================
# UNVERIFIED — Raspberry Pi required for complete boot validation
#
# Generates and installs unit files tailored to the current user and directory.
# ==============================================================================

set -euo pipefail

TARGET_USER="${1:-$USER}"
TARGET_HOME="${HOME:-/home/$TARGET_USER}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ONBOARD_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "=========================================================="
echo " SkyTracker Systemd Service Installer"
echo " Target User: $TARGET_USER"
echo " Working Dir: $ONBOARD_DIR"
echo " Status:      UNVERIFIED — Raspberry Pi required"
echo "=========================================================="

if [ "$EUID" -ne 0 ]; then
    echo "[!] Warning: Run with sudo to copy service files to /etc/systemd/system/"
    echo "    Example: sudo bash $0 $TARGET_USER"
fi

SYSTEMD_DIR="/etc/systemd/system"
SERVICE_FILE="$SYSTEMD_DIR/skytracker-api.service"

if [ -w "$SYSTEMD_DIR" ]; then
    echo "[*] Writing $SERVICE_FILE..."
    cat <<EOF > "$SERVICE_FILE"
[Unit]
Description=SkyTracker Central API & SDR Orchestrator
After=network.target mosquitto.service
Wants=mosquitto.service

[Service]
Type=simple
User=$TARGET_USER
WorkingDirectory=$ONBOARD_DIR
Environment=PYTHONUNBUFFERED=1
ExecStart=$ONBOARD_DIR/venv/bin/python api.py
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

    echo "[*] Reloading systemd daemon..."
    systemctl daemon-reload
    echo "[*] Service installed. To enable on boot: sudo systemctl enable skytracker-api.service"
    echo "[*] Note: Physical boot behavior remains UNVERIFIED until Raspberry Pi validation."
else
    echo "[*] Dry-run preview of service configuration:"
    cat <<EOF
[Unit]
Description=SkyTracker Central API & SDR Orchestrator
After=network.target mosquitto.service
Wants=mosquitto.service

[Service]
Type=simple
User=$TARGET_USER
WorkingDirectory=$ONBOARD_DIR
Environment=PYTHONUNBUFFERED=1
ExecStart=$ONBOARD_DIR/venv/bin/python api.py
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF
fi
