# SkyTracker Stabilization Regression Log

This log tracks regression verification across each phase of the systematic stabilization.

---

## Baseline State
* Date: 2026-10-02
* Initial Commit: `d5e61c1`
* RTL-SDR Blog V4: Verified working on raw `rtl_test` and `rtl_power`.
* Mosquitto Broker: Verified active on `127.0.0.1:1883`.
* Python 3.12: Core libraries verified.

## Phase 1 — Foundation & Repository Hygiene (BUG-007)
* Status: PASS
* Actions:
  - Created `.gitignore` excluding `venv/`, `*.pyc`, `*.db`, `logs/`, etc.
  - Rebuilt virtualenv using `python3 -m venv --system-site-packages` to eliminate broken foreign aarch64 binaries and hardcoded `/home/arun/` shebangs.
  - Updated `requirements.txt` with `beautifulsoup4` and `pytest`.
  - Created `skytracker_onboard/install_dependencies.sh` for reproducible setup.
* Verification:
  - `uvicorn --version`: 0.54.0
  - `pip --version`: 26.2.1
  - All critical modules imported successfully in venv: `fastapi`, `uvicorn`, `aiosqlite`, `scapy`, `paho.mqtt.client`, `bs4`, `gnuradio`, `gnuradio.gsm`, `osmosdr`.
