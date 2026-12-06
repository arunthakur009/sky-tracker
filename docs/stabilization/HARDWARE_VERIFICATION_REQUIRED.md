# SkyTracker — Hardware Verification Required Checklist

**Status:** UNVERIFIED — Raspberry Pi required  
**Context:**  
The stabilization phase verified all software architecture, database concurrency, API lifecycle, offline dashboard bundling, and single-SDR mutual exclusion on an Ubuntu development host equipped with an RTL-SDR Blog V4.

The Raspberry Pi single-board computer is **currently unavailable**. Therefore, the following physical, thermal, electrical, and OS-level integrations are prepared in code but **explicitly unverified** until the physical Raspberry Pi is connected.

---

## 1. Physical Raspberry Pi Verification Checklist

| Item | Subsystem | Verification Requirement | Current Status | Notes & Test Procedure |
| :--- | :--- | :--- | :--- | :--- |
| **HW-01** | Wi-Fi Access Point | Physical radio broadcast of `SKYTRACKER_LINK` SSID | `UNVERIFIED — Raspberry Pi required` | Run `sudo ./setup_ap.sh` on Pi OS; verify SSID broadcast via external Wi-Fi analyzer. |
| **HW-02** | Wireless Interface Detection | Auto-detection of Pi onboard Wi-Fi (`wlan0`) | `UNVERIFIED — Raspberry Pi required` | Verify `setup_ap.sh` detects Pi onboard Broadcom/Cypress chip without arguments. |
| **HW-03** | DHCP Lease & Routing | DHCP assignment on `192.168.4.1/24` subnet | `UNVERIFIED — Raspberry Pi required` | Connect smartphone/laptop to hotspot and verify valid IP lease in `192.168.4.x`. |
| **HW-04** | Systemd Boot Sequence | Clean auto-start on cold boot | `UNVERIFIED — Raspberry Pi required` | Power-cycle Pi; verify `mosquitto.service` starts before `skytracker-api.service`. |
| **HW-05** | API Auto-Start | API listening on port 8000 on headless boot | `UNVERIFIED — Raspberry Pi required` | Verify `curl http://localhost:8000/api/health` succeeds immediately after boot. |
| **HW-06** | Mosquitto Startup | Local MQTT broker active on port 1883 | `UNVERIFIED — Raspberry Pi required` | Verify systemd socket and port binding for Mosquitto on Pi OS. |
| **HW-07** | RTL-SDR USB Stability | Sustained USB power delivery under RF load | `UNVERIFIED — Raspberry Pi required` | Verify RTL-SDR Blog V4 does not trigger USB resets/brownouts under 500mA load. |
| **HW-08** | Sustained SDR Operation | 2+ hours continuous wideband spectrum sweep | `UNVERIFIED — Raspberry Pi required` | Run `gsm_node.py` via API for 120 minutes; monitor for dropped USB bulk transfers. |
| **HW-09** | Thermal Behavior | Pi CPU throttling and temperature monitoring | `UNVERIFIED — Raspberry Pi required` | Monitor `vcgencmd measure_temp` during continuous sampling (`samp_rate=2e6`). |
| **HW-10** | Power Stability | 5V rail voltage under concurrent RF + AP load | `UNVERIFIED — Raspberry Pi required` | Inspect `dmesg` for undervoltage warnings (`Under-voltage detected!`). |
| **HW-11** | Headless Boot | Boot without HDMI monitor attached | `UNVERIFIED — Raspberry Pi required` | Power on without display; ensure all services start without graphical display manager. |
| **HW-12** | Mobile Client Connection | Reaching web dashboard from mobile browser | `UNVERIFIED — Raspberry Pi required` | Open `http://192.168.4.1:8000/` from mobile device connected to `SKYTRACKER_LINK`. |
| **HW-13** | Offline Dashboard | Full UI render without upstream WAN gateway | `UNVERIFIED — Raspberry Pi required` | Ensure no DNS resolution hangs occur when mobile phone has no cellular data. |
| **HW-14** | Physical Field Deployment | Operation on portable drone/battery pack | `UNVERIFIED — Raspberry Pi required` | Validate field battery endurance (e.g. 5000mAh 5V power bank duration). |

---

## 2. Validation Procedure Once Raspberry Pi is Connected

```bash
# 1. Connect RTL-SDR Blog V4 to Pi USB 3.0 port
lsusb
rtl_test -t

# 2. Configure and test Access Point
cd ~/sky-tracker/skytracker_onboard
sudo ./setup_ap.sh wlan0

# 3. Verify Mosquitto
systemctl status mosquitto

# 4. Install and enable systemd API service
sudo ./systemd/install_systemd.sh pi
sudo systemctl enable skytracker-api.service
sudo systemctl start skytracker-api.service

# 5. Connect mobile phone to SKYTRACKER_LINK (password: rescueadmin)
# Browse to: http://192.168.4.1:8000/
# Click "Catch IMSIs" and monitor dmesg and vcgencmd measure_temp
```
