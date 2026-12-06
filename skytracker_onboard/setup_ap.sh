#!/usr/bin/env bash
# ==============================================================================
# SkyTracker Wi-Fi Access Point Configuration Script
# ==============================================================================
# UNVERIFIED — Raspberry Pi required for physical radio/DHCP verification
#
# Configures a standalone Wi-Fi Access Point using NetworkManager (nmcli).
# SSID:     SKYTRACKER_LINK
# Password: rescueadmin
# Gateway:  192.168.4.1/24
#
# Usage:
#   sudo ./setup_ap.sh [interface]
# Example:
#   sudo ./setup_ap.sh wlan0
#   sudo ./setup_ap.sh
# ==============================================================================

set -euo pipefail

echo "=========================================================="
echo " SkyTracker Wi-Fi Access Point Setup"
echo " Status: UNVERIFIED — Raspberry Pi required"
echo "=========================================================="

# Check nmcli availability
if ! command -v nmcli > /dev/null 2>&1; then
    echo "[!] Error: NetworkManager CLI (nmcli) is required but not installed." >&2
    exit 1
fi

# 1. Determine target wireless interface
WLAN_IF="${1:-}"

if [ -z "$WLAN_IF" ]; then
    echo "[*] No wireless interface specified. Detecting active Wi-Fi adapters..."
    
    # Try detecting via nmcli wifi devices (excluding p2p)
    WLAN_IF=$(nmcli -t -f DEVICE,TYPE device 2>/dev/null | grep ':wifi$' | head -n 1 | cut -d: -f1 || true)
    
    # Fallback to sysfs inspection if nmcli returned nothing
    if [ -z "$WLAN_IF" ]; then
        for iface_path in /sys/class/net/*; do
            if [ -d "$iface_path/wireless" ] || [ -e "$iface_path/phy80211" ]; then
                WLAN_IF="$(basename "$iface_path")"
                break
            fi
        done
    fi
fi

# 2. Validate interface existence
if [ -z "$WLAN_IF" ]; then
    echo "[!] Error: No Wi-Fi adapter detected on this system." >&2
    echo "    Please plug in a compatible wireless adapter or specify the interface explicitly:" >&2
    echo "    Usage: sudo $0 <interface_name>" >&2
    exit 1
fi

if [ ! -d "/sys/class/net/$WLAN_IF" ]; then
    echo "[!] Error: Specified wireless interface '$WLAN_IF' does not exist in /sys/class/net/." >&2
    echo "    Available network devices: $(ls /sys/class/net | tr '\n' ' ')" >&2
    exit 1
fi

echo "[*] Target wireless interface: $WLAN_IF"

# 3. Check privileges
if [ "${EUID:-$(id -u)}" -ne 0 ]; then
    echo "[!] Warning: Setting up NetworkManager connections usually requires root." >&2
    echo "    If this command fails with authorization errors, re-run with sudo:" >&2
    echo "    sudo $0 $WLAN_IF" >&2
fi

# 4. Remove existing skytracker_ap connection if present
if nmcli -t -f NAME con show 2>/dev/null | grep -Fxq "skytracker_ap"; then
    echo "[*] Removing existing 'skytracker_ap' NetworkManager profile..."
    nmcli con delete "skytracker_ap" > /dev/null 2>&1 || true
fi

# 5. Create new Wi-Fi Access Point connection
echo "[*] Provisioning SKYTRACKER_LINK Access Point on $WLAN_IF..."
nmcli con add type wifi \
    ifname "$WLAN_IF" \
    con-name skytracker_ap \
    autoconnect yes \
    ssid "SKYTRACKER_LINK" > /dev/null

nmcli con modify skytracker_ap \
    802-11-wireless.mode ap \
    802-11-wireless.band bg \
    ipv4.method shared \
    ipv4.addresses 192.168.4.1/24

nmcli con modify skytracker_ap \
    wifi-sec.key-mgmt wpa-psk \
    wifi-sec.psk "rescueadmin"

# 6. Activate AP connection
echo "[*] Bringing up 'skytracker_ap' interface..."
if nmcli con up skytracker_ap; then
    echo ""
    echo "=========================================================="
    echo " [✓] Access Point 'SKYTRACKER_LINK' is active!"
    echo "     Interface: $WLAN_IF"
    echo "     IP Address: 192.168.4.1"
    echo "     Password:   rescueadmin"
    echo "     Dashboard:  http://192.168.4.1:8000/"
    echo "=========================================================="
    echo "[*] Physical wireless reachability and client DHCP:"
    echo "    UNVERIFIED — Raspberry Pi required"
else
    echo "[!] Failed to bring up access point on $WLAN_IF." >&2
    echo "    Ensure Wi-Fi radio is unblocked: rfkill unblock wifi" >&2
    exit 1
fi
