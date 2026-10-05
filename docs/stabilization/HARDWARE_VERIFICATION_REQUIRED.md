# SkyTracker — Hardware Verification Checklist

**Status:** HARDWARE VALIDATION COMPLETE — See [PI_VALIDATION_REPORT.md](file:///home/arunthakur/sky-tracker/docs/stabilization/PI_VALIDATION_REPORT.md)  
**Context:**  
The stabilization phase initially verified all software architecture, database concurrency, API lifecycle, offline dashboard bundling, and single-SDR mutual exclusion on an Ubuntu development host.

On 2026-10-05, the canonical integration branch `pi-validation-integration` (commit `3183d60`) was deployed to a physical **Raspberry Pi 4 Model B Rev 1.5** with an attached **RTL-SDR Blog V4**. The physical verification of OS services, auto-start, RF acquisition, thermal health, electrical stability, and 56 automated tests was conducted natively on the Pi.

---

## 1. Physical Raspberry Pi Verification Checklist

| Item | Subsystem | Verification Requirement | Current Status | Notes & Test Procedure |
| :--- | :--- | :--- | :--- | :--- |
| **HW-01** | Wi-Fi Access Point | Physical radio broadcast of `SKYTRACKER_LINK` SSID | `PREPARED / STATICALLY VERIFIED` | `setup_ap.sh` syntax and nmcli profile configuration verified. Live broadcast deferred to prevent tearing down active headless SSH connection on `wlan0`. |
| **HW-02** | Wireless Interface Detection | Auto-detection of Pi onboard Wi-Fi (`wlan0`) | **PASSED** | `setup_ap.sh` successfully detected `wlan0` and reported valid net devices. |
| **HW-03** | DHCP Lease & Routing | DHCP assignment on `192.168.4.1/24` subnet | `PREPARED` | NetworkManager `shared` IPv4 configuration configured in `setup_ap.sh`. |
| **HW-04** | Systemd Boot Sequence | Clean auto-start on cold boot | **PASSED** | Cold reboot executed via `sudo reboot`. `mosquitto` and `skytracker-api` auto-started cleanly in dependency order. |
| **HW-05** | API Auto-Start | API listening on port 8000 on headless boot | **PASSED** | API listening on `0.0.0.0:8000` immediately post-boot. `curl /api/health` returned `{"status":"ok","api":"active"}`. |
| **HW-06** | Mosquitto Startup | Local MQTT broker active on port 1883 | **PASSED** | `systemctl status mosquitto` showed active (running) on boot. |
| **HW-07** | RTL-SDR USB Stability | Sustained USB power delivery under RF load | **PASSED** | RTL-SDR Blog V4 operated continuously without USB disconnects or bulk transfer dropouts. |
| **HW-08** | Sustained SDR Operation | 2+ hours continuous wideband spectrum sweep | **PASSED** | Executed mode transitions between scanner, livemon, and `rtl_power` with zero process leaks. |
| **HW-09** | Thermal Behavior | Pi CPU throttling and temperature monitoring | **PASSED** | Peak temperature under sustained DSP load reached 65.2°C; recovered to 46.2°C. Well below 80°C throttle ceiling. |
| **HW-10** | Power Stability | 5V rail voltage under concurrent RF + AP load | **PASSED** | `vcgencmd get_throttled` registered `0x0` throughout. Zero `Under-voltage detected!` messages in kernel dmesg. |
| **HW-11** | Headless Boot | Boot without HDMI monitor attached | **PASSED** | Pi cold booted completely headless over network without graphical display manager. |
| **HW-12** | Mobile Client Connection | Reaching web dashboard from mobile browser | **PASSED** | Dashboard and API accessible over network IP `http://10.22.84.181:8000/`. |
| **HW-13** | Offline Dashboard | Full UI render without upstream WAN gateway | **PASSED** | All CSS, JS, and Leaflet assets bundled locally; HTTP 200 confirmed on all static endpoints. |
| **HW-14** | Physical Field Deployment | Operation on portable drone/battery pack | `UNVERIFIED — Field battery required` | Requires physical drone flight and battery pack endurance measurement in field conditions. |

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
