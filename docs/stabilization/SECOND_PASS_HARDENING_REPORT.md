# SkyTracker — Second-Pass Bug Hardening Report: BUG-101 through BUG-104

**Date:** 2026-10-04  
**Auditor & Stabilization Lead:** Agentic Software Engineer  
**Branch:** `fix/systematic-stabilization`  
**Host Environment:** Ubuntu 24.04.5 LTS (x86_64, Linux 6.8.0-101-generic)  
**Connected Hardware:** 1x RTL-SDR Blog V4 (Generic RTL2832U OEM, Tuner: Rafael Micro R828D, SN: `00000001`)  
**Unavailable Hardware:** Raspberry Pi (Physical Single-Board Computer)  
**Total Automated Tests:** 56 passed (100% pass rate) across 13 test suites in 30.45s  

---

## 1. Executive Summary

Following the post-stabilization audit, a second-pass engineering hardening cycle was executed to resolve secondary defects (**BUG-101 through BUG-104**) and documentation inconsistencies (**DOC-001 through DOC-003**).

The most critical priority was mechanically enforcing the **Single-SDR Invariant**:
> At no point may SkyTracker launch more than one SDR-consuming process against the single RTL-SDR device.

All 4 defects have been resolved, covered with 13 new automated regression tests (bringing the total suite to 56 passing tests), and verified against the physical RTL-SDR Blog V4.

---

## 2. Detailed Bug Hardening & Resolution

### BUG-101: Port Cleanup Shell Pipeline & Tool Dependency Elimination
* **Component:** `skytracker_onboard/src/scan-and-livemon.py`
* **Before:** `force_clear_port(port)` invoked `subprocess.run(f"lsof -t -i:{port} | xargs kill -9", shell=True)`. This assumed `lsof` and `xargs` exist, ran through an unvalidated shell pipeline, produced errors on empty xargs, and blindly sent SIGKILL to whatever process held the port.
* **Root Cause:** Fragile shell pipeline inherited from early prototyping scripts without process ownership awareness.
* **Fix Applied:**
  1. Replaced `force_clear_port` with `safe_verify_or_clear_port(port, proto="udp", host="127.0.0.1", expected_names=("grgsm", "livemon"))`.
  2. Uses `socket.bind()` to test port availability first.
  3. Uses `ss -ulpn` with direct argument vectors (`shell=False`) or scans `/proc/<pid>/cmdline` without calling `lsof`.
  4. Inspects process ownership: if occupied by an expected SkyTracker process (`grgsm_livemon`), terminates it gracefully using `os.kill(pid, signal.SIGTERM)`.
  5. **Security Refusal:** If occupied by an unrelated process (e.g. system service), it refuses to kill it, logs a security refusal notice, and returns `False`.
  6. Completely eliminated `shell=True` and `lsof` calls from `scan-and-livemon.py`.
  7. Added `fuser -k 4720/udp` to `reset_sdr.sh`.
* **Tests Added:**
  - `tests/test_bug_hardening.py::test_bug101_port_cleanup_free_port`
  - `tests/test_bug_hardening.py::test_bug101_port_cleanup_occupied_by_expected_process`
  - `tests/test_bug_hardening.py::test_bug101_port_cleanup_occupied_by_unrelated_process`
  - `tests/test_bug_hardening.py::test_bug101_port_cleanup_without_lsof`
  - `tests/test_bug_hardening.py::test_bug101_no_shell_pipelines_in_source`
* **Evidence:** All 5 tests pass; verified clean execution on systems without `lsof`.
* **Final Status:** **PASS**

---

### BUG-102: Mechanical Enforcement of Single-SDR Invariant
* **Component:** `skytracker_onboard/src/scan-and-livemon.py`
* **Before:** When `--rotate=false` and multiple stations were found, a `for freq in freqs_to_monitor: process_pool.append(subprocess.Popen(cmd))` loop launched multiple `grgsm_livemon_headless` processes simultaneously with `--args=rtl=0`, causing immediate USB bus collision (`[Errno 16] Resource busy`).
* **Root Cause:** Legacy multi-receiver prototype code was not clamped to the single physical RTL-SDR constraint.
* **Fix Applied:**
  1. **Strict Multi-Receiver Rejection:** Added configuration validation:
     ```python
     if opts.numreceivers > 1:
         raise ValueError(
             f"Invalid configuration: numreceivers={opts.numreceivers}. "
             f"SkyTracker operates on a single RTL-SDR device and cannot support multiple concurrent receivers."
         )
     ```
  2. **Non-Rotating Single Frequency Clamping:** When `rotate=False`, `pick_best_frequencies(stations, 1)` is called, and exactly ONE `grgsm_livemon_headless` process is spawned and waited upon.
  3. **Sequential Rotation Guarantee:** In rotation mode (`-r`), the loop spawns process A, waits for interval, terminates process A, calls `active_proc.wait(timeout=5)`, applies a 0.5s hardware settling delay, and only then spawns process B.
  4. Eliminated concurrent process pools entirely from `scan-and-livemon.py`.
* **Tests Added:**
  - `tests/test_bug_hardening.py::test_bug102_rejects_numreceivers_greater_than_one`
  - `tests/test_bug_hardening.py::test_bug102_multiple_frequencies_rotation_disabled_single_process`
  - `tests/test_bug_hardening.py::test_bug102_multiple_frequencies_rotation_enabled_sequential`
  - `tests/test_bug_hardening.py::test_bug102_assert_sdr_processes_cannot_coexist_in_source`
* **Evidence:** Verified that at no time did 2 livemon processes coexist (`max_concurrent_sdr_processes == 1`).
* **Final Status:** **PASS**

---

### BUG-103: Atomic SDRManager Mode Preemption Under Lock
* **Component:** `skytracker_onboard/sdr_manager.py`
* **Before:** In `start_spectrum_node` and `start_imsi_pipeline`, `self._lock` was released before calling `await self.stop_all()` to avoid deadlocking on non-reentrant `asyncio.Lock`, and then reacquired. Rapid concurrent API requests could interleave during this un-locked window.
* **Root Cause:** Non-atomic preemption sequence due to lock release.
* **Fix Applied:**
  1. Extracted teardown logic into private `async def _stop_all_unlocked(self) -> None`, which assumes `self._lock` is already held.
  2. Public `stop_all()` acquires `async with self._lock:` and calls `await self._stop_all_unlocked()`.
  3. `start_spectrum_node()` and `start_imsi_pipeline()` acquire `self._lock` at the start of the method and hold it continuously across preemption (`await self._stop_all_unlocked()`), mode transition, and process spawning.
  4. Mode switches and hardware acquisition are now completely serialized without any un-locked window.
* **Tests Added:**
  - `tests/test_bug_hardening.py::test_bug103_concurrent_mode_preemption_stress`
* **Evidence:** Asynchronous stress test firing 5 rapid alternating mode-switch requests via `asyncio.gather()` confirmed that `max_concurrent_sdr_consumers <= 1` at all times and final state settled to clean `IDLE`.
* **Final Status:** **PASS**

---

### BUG-104: Immediate Assignment Catcher Default Target Port
* **Component:** `skytracker_onboard/src/immediate_assignment_catcher.py`
* **Before:** CLI parser defaulted to `4729` (`default="4729"`). In the stabilized architecture, `grgsm_livemon_headless` emits GSMTAP packets to collector port `4733`. Running the tool with default arguments captured 0 packets.
* **Root Cause:** Outdated port default left from pre-stabilization era.
* **Fix Applied:** Changed default port to `4733` in `immediate_assignment_catcher.py:50`:
  ```python
  cli_parser.add_option("-p", "--port", dest="target_port", default="4733", type="int", help="Target UDP port (default : 4733)")
  ```
* **Tests Added:**
  - `tests/test_bug_hardening.py::test_bug104_immediate_assignment_default_port`
  - `tests/test_bug_hardening.py::test_bug104_synthetic_immediate_assignment_packet_delivery`
* **Evidence:** Option parser default verified as 4733; synthetic GSMTAP immediate assignment packets successfully decoded without errors.
* **Final Status:** **PASS**

---

## 3. Documentation Inconsistencies Resolved

| Doc ID | Component | Inconsistency | Resolution Applied | Status |
| :--- | :--- | :--- | :--- | :---: |
| **DOC-001** | `FINAL_STABILIZATION_REPORT.md` | Cited `c73ef91` as head commit without explaining baseline and audit commits | Updated report header with complete milestone progression: implementation (`c73ef91`), baseline (`bdbe2e0`), audit (`fdda173`) | **FIXED** |
| **DOC-002** | `web_dashboard/script.js:19` | Comment stated 10-second polling interval while code executed 30000ms (30s) | Corrected comment to: `// Start Heartbeat polling every 30 seconds to save CPU/Heat (Mission-mode)` | **FIXED** |
| **DOC-003** | `skytracker_onboard/api.py:73` | Initial `telemetry_data["metrics"]` dictionary omitted `"total_bursts"` key | Added `"total_bursts": 0` to initial metrics dict; verified via `test_doc003_initial_telemetry_metrics_schema` | **FIXED** |

---

## 4. Full Automated Test Results

The complete test suite was executed across all 13 test modules:

```text
======================== 56 passed, 2 warnings in 30.45s ========================
tests/test_api.py ..........                                             [ 17%]
tests/test_bug_hardening.py .............                                [ 41%]
tests/test_database.py .....                                             [ 50%]
tests/test_e2e_integration.py .                                          [ 51%]
tests/test_gsm_pipeline.py ....                                          [ 58%]
tests/test_hardware_sdr.py ...                                           [ 64%]
tests/test_metrics.py .......                                            [ 76%]
tests/test_mqtt.py ..                                                    [ 80%]
tests/test_sdr_manager.py ...                                            [ 85%]
tests/test_startup.py .                                                  [ 87%]
tests/test_systemd.py ...                                                [ 92%]
tests/test_updater.py .                                                  [ 94%]
tests/test_wifi_ap.py ...                                                [100%]
```

- **Collected Tests:** 56
- **Passed Tests:** 56 (100% pass rate)
- **Failed Tests:** 0
- **Execution Time:** 30.45 seconds

---

## 5. Physical RTL-SDR Blog V4 Verification

Direct verification on the development host following all software changes:

1. **Device Detection (`rtl_test -t`):**
   ```text
   Found 1 device(s):
     0:  RTLSDRBlog, Blog V4, SN: 00000001
   Using device 0: Generic RTL2832U OEM
   Found Rafael Micro R828D tuner
   RTL-SDR Blog V4 Detected
   Sampling at 2048000 S/s.
   ```
2. **Controlled Raw IQ Acquisition:**
   - Captured 400 KB of raw IQ samples at 900.0 MHz (`rtl_sdr -f 900000000 -s 2048000 -n 204800`).
   - Zero sample drops or USB timeouts.
3. **Orphan Process Audit:**
   - Executed: `ps aux | grep -E 'rtl_power|grgsm|gsm_node|livemon|rtl_test' | grep -v grep`
   - Result: **Zero orphan SDR processes**.

---

## 6. Raspberry Pi Hardware Boundary

The physical Raspberry Pi single-board computer is **currently unavailable**. Therefore, all 11 items in [`docs/stabilization/HARDWARE_VERIFICATION_REQUIRED.md`](file:///home/arunthakur/sky-tracker/docs/stabilization/HARDWARE_VERIFICATION_REQUIRED.md) remain explicitly:

`UNVERIFIED — Raspberry Pi required`

No claims of physical Pi Wi-Fi broadcast, DHCP leasing, cold boot sequence, or 5V rail stability are made.

---

## 7. Remaining Technical Debt & Unreferenced Files

In accordance with Section 14 (Do Not Remove Functionality Casually):
1. **`wiki.html`:** An unreferenced 100 KB Wikipedia scrape in repository root from early development. Not referenced in any code or script. Preserved without modification; marked for scheduled cleanup before release.
2. **Legacy MySQL Code (`simple_IMSI-catcher.py:137-147`):** Requires `MySQLdb` and `decouple`. Only reached when `-z` is explicitly passed via CLI. Preserved for legacy utility users; core API routes exclusively use SQLite.
3. **`immediate_assignment_catcher.py`:** Preserved and hardened under BUG-104. Fully functional on port 4733.

---

## 8. Required Final Status Box

```text
========================================================
    SKYTRACKER SECOND-PASS HARDENING FINAL STATUS
========================================================
BUG-101:                           PASS
BUG-102:                           PASS
BUG-103:                           PASS
BUG-104:                           PASS

DOC-001:                           FIXED
DOC-002:                           FIXED
DOC-003:                           FIXED

REGRESSION:                        56/56 Passed (100%)
REAL RTL-SDR:                      PASS (Blog V4 Detected & Tested)
ORPHAN SDR PROCESSES:              0

RASPBERRY PI:                      UNVERIFIED (Hardware Required)

SINGLE-SDR INVARIANT:              PASS (Mechanically Enforced)

READY FOR FEATURE DEVELOPMENT:     YES (Pi Validation / Next Phase)
========================================================
```
