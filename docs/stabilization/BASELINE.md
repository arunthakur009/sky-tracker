# SkyTracker Stabilization Baseline

**Timestamp:** 2026-10-02T21:16:00+05:30  
**Branch:** `fix/systematic-stabilization`  
**Base Commit:** `d5e61c1` ("Added Readme")  

---

## 1. Environment & Hardware Specifications

| Component | Specification |
| :--- | :--- |
| **Operating System** | Ubuntu 24.04.5 LTS (Noble Numbat) |
| **Kernel** | Linux 6.8.0-101-generic x86_64 |
| **System Python** | Python 3.12.3 (`/usr/bin/python3`) |
| **GNU Radio** | 3.10.9.2 |
| **gr-gsm** | 1.0.0~20220727-1build10 (system package) |
| **RTL-SDR Tools** | 2.0.1-2build1 (`rtl_test`, `rtl_power`, `rtl_fm`, `rtl_tcp`) |
| **MQTT Broker** | Mosquitto version 2.0.18 (`127.0.0.1:1883`) |
| **Connected SDR Hardware** | RTL-SDR Blog V4 (USB Realtek RTL2838 / Rafael Micro R828D Tuner, SN: `00000001`) |
| **Unavailable Hardware** | Raspberry Pi (Single-board computer not connected) |
| **SDR Count** | 1 (Single SDR setup) |

---

## 2. Current Database State

* **Location:** `skytracker_onboard/skytracker_imsis.db`
* **Schema Tables:**
  * `observations`: 0 records
  * `rf_bursts`: 305 records (from previous test session on 2026-04-18)
* **Journal Mode:** `delete` (WAL mode not enabled)
* **Known Split:** `gsm_node.py` previously resolved `DB_FILE = "skytracker_imsis.db"`, writing to repo root while `api.py` read from `skytracker_onboard/skytracker_imsis.db`.

---

## 3. Current Known Bug Inventory (from Initial Audit)

| Bug ID | Severity | Summary | Location |
| :--- | :--- | :--- | :--- |
| **BUG-001** | CRITICAL | Downlink UDP port collision (4733) & packet misdirection (sent to 4729) | `scan-and-livemon.py`, `simple_IMSI-catcher.py` |
| **BUG-002** | HIGH | Split SQLite database paths between `gsm_node.py` and `api.py` | `gsm_node.py`, `api.py` |
| **BUG-003** | HIGH | Leaflet map never initialized (`initMap()` never called) | `web_dashboard/script.js` |
| **BUG-004** | HIGH | Dashboard table schema mismatch (`operator`/`description` vs `imsioperator`/`imsibrand`) | `web_dashboard/script.js`, `simple_IMSI-catcher.py` |
| **BUG-005** | HIGH | Carrier updater relative path crash & missing `beautifulsoup4` | `api.py`, `requirements.txt` |
| **BUG-006** | MEDIUM | API documentation omits `/api/` prefix (404/405 errors) | `skytracker_onboard/README.md` |
| **BUG-007** | MEDIUM | Committed broken virtual environment with aarch64 binaries & `/home/arun/` shebangs | `skytracker_onboard/venv/` |
| **BUG-008** | MEDIUM | Hardcoded `/home/arun/` user/paths in systemd service units & missing API service | `skytracker_onboard/systemd/` |
| **BUG-009** | MEDIUM | Uncontrolled SDR hardware contention on single dongle | `api.py`, `gsm_node.py`, `scan-and-livemon.py` |
| **BUG-010** | MEDIUM | Dashboard depends on external CDNs, breaking offline field deployment | `web_dashboard/index.html`, `script.js` |
| **BUG-011** | LOW | "Total Caught" metric clamped to SQL query limit (50) | `web_dashboard/script.js` |
| **BUG-012** | LOW | Hardcoded `wlan0` Wi-Fi interface in AP setup script | `skytracker_onboard/setup_ap.sh` |
| **BUG-013** | LOW | SQLite default `DELETE` journal mode risks database lock errors | `simple_IMSI-catcher.py`, `gsm_node.py`, `api.py` |

---

## 4. Current Feature Status (Audit Baseline)

* Total Features: 24
* 🟢 PASS: 10 (41.7%)
* 🟡 PARTIAL: 5 (20.8%)
* 🔴 FAIL: 8 (33.3%)
* ⚪ UNVERIFIED: 1 (4.2%) — Raspberry Pi Wi-Fi AP
