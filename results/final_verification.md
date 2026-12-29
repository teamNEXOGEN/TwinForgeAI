# TwinForgeAI — Final QA Verification Report

- **Verification Date:** 2026-12-27
- **Asset:** `centrifugal_pump_01` (`PUMP-CW-01` · Centrifugal Water Pump, 9 components, 9 signals)
- **Verification Environment:** Fresh clone `/tmp/twinforge-qa-clone` synced with workspace fixes, production frontend build (`vite build` + `vite preview` on `127.0.0.1:5179`) talking directly via CORS to FastAPI `uvicorn backend.app.main:app` on `127.0.0.1:8019` (`TWINFORGE_ENGINE=twinforge`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`). Pre-existing host processes bound to `:8000`/`:5173` were excluded.
- **UI Console Errors:** `0` page errors (`consoleErrors: []`) across headless Chromium (`Playwright`) 1920×1080 E2E pass.

---

## 1. Acceptance Criteria Summary (12/12 Evaluated)

| # | Acceptance Criterion | Result | Key Observed Evidence & Raw Numbers |
|---:|---|---|---|
| 1 | Header shows engine `twinforge`, all models loaded, version hash | **PASS** | Header rendered `Engine: twinforge · AI/ML Engine`, `Models loaded: 3/3`, `forecaster loaded`, `Link: Live`, `fallbackBannerCount=0`; tooltip carried SHA-256 prefixes (`baseline_ridge` `88a522663319`, `fault_classifier` `d617548dec83`, `rul_forecaster` `f52c3ed09bb8`). `/api/health` returned `status="ok"`, `engine="twinforge"`, `scikit_learn="1.5.1"`, `numpy="1.26.4"`. |
| 2 | Live RUL MAE ≤ 2× offline & coverage > 80% (`bearing_wear`, `cavitation`, `overheating`, `seal_leakage`) | **PARTIAL FAIL** | 10-seed `eval_live.py` (`201..210`) + single `seed=42`: **`cavitation`** (live `3.07h` vs offline `2.24h`, ratio `1.37×`, cov `96.5%`) & **`seal_leakage`** (live `1.90h` vs offline `1.88h`, ratio `1.01×`, cov `98.5%`) **PASS**. **`overheating`** cov **PASS (`100.0%`)**, MAE `4.23h` vs `2.01h` (`2.10×`, 95% CI `[2.44h, 6.02h]`; `seed=42`: `7.61h`, cov `100%`). **`bearing_wear`** **FAIL**: 10-seed live MAE `4.50h` vs offline `1.53h` (`2.93×`), cov `76.54%` (`seed=42`: `5.63h`, cov `71.11%`). |
| 3 | `normal_operation` & `high_load_normal`: 0 alerts over 1,000 ticks | **PASS** | `normal_operation`: `0 / 1000` non-normal status ticks, `0` v1/v2 alerts. `high_load_normal`: `0 / 1000` non-normal status ticks, `0` v1/v2 alerts. |
| 4 | `sensor_stuck`, `sensor_dropout`, `sensor_drift`: never Critical, diagnosis says sensor fault | **PASS (adapter) / FAIL (pre-mask drift alarm check)** | Over 130 ticks (`seed=42`): all 3 scenarios `never_critical=True` (no `critical` status), `sensor_fault` verdict active (`130`, `130`, `121` ticks), min health `0.946`, `0` v2 asset component alerts. **However**, `Backend/backend/tests/test_unified_detector_windows.py` (`seed=102`) & `eval_live.py` (`201..210`) observed pre-suppression `sensor_drift` asset alarms (`4` ticks on `seed=102`; `31` ticks across 10 seeds, FAR `0.0646`), and `run_robustness_tests.py` saw `30` disruption alarms. |
| 5 | All faults, multi-fault, extreme weather & historical replay start from Judge Console | **PASS** | Judge Console (`J`, unlocked with judge token) renders all `15` scenario injection buttons (`0` missing). Verified `extreme_weather`, `multi_fault`, `bearing_wear`, `cavitation` injection & historical replay (`"warned 8 h earlier than the threshold alarm"`). |
| 6 | UI shows 9 components & 9 signals; screenshots match live app | **PASS** | Live DOM rendered `9` component tiles and `9` telemetry signal rows (`VIB`, `BT`, `MT`, `PS`, `PD`, `Q`, `RPM`, `CURR`, `SL`). All screenshots in `submission/evidence/screenshots/` re-captured directly from `:5179` production build. |
| 7 | No diagnosis mode flips in first 20 ticks; confidence varies | **PARTIAL FAIL** | `8/9` pump fault modes (`bearing_wear`, `cavitation`, `overheating`, `seal_leakage`, `suction_blockage`, `coupling_looseness`, `volute_erosion`, `wear_ring_clearance`) detected within ticks `11..17` with `0` mode flips and `2..9` distinct confidences (`0.0256`–`0.9977`). **`shaft_misalignment`** (`seed=42`) first detected at **`tick 21`** (`10.5 h` twin time, `0` detections in ticks `1..20`; `0` flips across its first `20` detected ticks, `35` distinct confidences over `60` ticks). |
| 8 | What-if feeds recommendation; no contradictory decision fields | **PASS** | `results/metrics_a3_whatif.json` has `0` contradictions. Live `POST /api/whatif` returns `baseline`, `result`, `sensitivity_band` (`9` cases), `optimizer_curve` (`20` points, `optimal_repair_at_h=12`, `chosen_repair_at_h=14`), `assumptions`, and adaptive `recommendation` (`"Continue monitoring"` -> `"Schedule bearings replacement immediately"` on `+30d` delay). UI shows assumptions & sensitivity immediately. |
| 9 | Approve, modify & reject persist with reason and appear on timeline | **PASS** | Verified via both API & Chromium UI across `reject` (`"UI QA reject false spike check"`), `modify` (overriding to `INSPECT` with `"UI QA modify to inspect"`), and `approve` (`"UI QA approve overhaul"`). Audit log ordered `["reject", "modify", "approve"]`; work orders `1`, `2` created; timeline recorded `14` events. |
| 10 | Two browsers run independent sessions; unauthenticated control calls return 401 | **PASS** | Unauthenticated `POST` to `/api/scenarios/inject`, `/api/replay/reset`, `/api/approval`, `/api/admin/engine` all returned HTTP `401`. Concurrent Chromium Context A (`bearing_wear`) remained `bearing_wear` while Context B (`cavitation`) independently entered `cavitation`. |
| 11 | p95 ingest-to-UI latency < 1 s; HTTP p95 < 100 ms while ticking | **PASS (with lock caveat)** | Polling `GET /api/v2/state` while ticking: **`49.31 ms`** client p95 (`< 100 ms`). Server-measured `ingest_to_ws_ms`: **`777.02 ms`** p95 (`< 1000 ms`; `cycle_ms` p95 `268.6 ms`). *Caveat*: aggregate `server_api_ms` across all routes (including write-lock-contended `POST /api/whatif`, `/api/scenarios/inject`, `/api/approval`) had p50 `1.45 ms`, p95 `705.89 ms`. Offline `scripts/benchmark_latency.py` measured `sync_latency` p95 `36.05 ms` and `whatif_response` p95 `25.35 ms`. |
| 12 | Every number on Evidence page traces to a JSON file or live episode | **PASS** | `/api/evaluation/benchmark` loaded all benchmark JSONs (`a1_monitoring`, `a2_prediction`, `a3_whatif`, `diagnosis_calibration`, `live_metrics`, `localization`, `latency`, `robustness`, `ood_evaluation`, `public_bearing`, `stress_tests`). Evidence page rendered all `7` S1–S7 badges, OOD table, NASA IMS public bearing card, and live episode metrics (`91 ticks`, Ground Truth labelled evaluation-only). |

---

## 2. Detailed Raw Results by Verification Suite

### 2.1 Live RUL vs Offline Benchmark (Criterion 2)

Post-fix comparison (`TruthLog.mark_failed` applied for `load_driven` thermal trips) across `eval_live.py` (`10` held-out seeds `201..210`, `samples_per_tick=30`) and single-seed `seed=42` (`100` ticks):

| Fault Mode | Offline MAE (h) | Offline Cov. | Live 10-Seed MAE (h) [95% CI] | Live 10-Seed Cov. [95% CI] | `seed=42` Live MAE / Cov. | Ratio (`10-seed` / `seed=42`) | Pass (`≤2×` & `>80%`)? |
|---|---:|---:|---:|---:|---:|---:|---|
| `bearing_wear` | `1.5342` | `100.0%` | `4.50` `[3.86, 5.14]` | `76.54%` `[70.6%, 82.5%]` | `5.6333h` / `71.11%` | `2.93×` / `3.67×` | **FAIL** |
| `cavitation` | `2.2440` | `84.38%` | `3.07` `[2.63, 3.51]` | `96.47%` `[92.8%, 100%]` | `1.3661h` / `100.0%` | `1.37×` / `0.61×` | **PASS** |
| `overheating` | `2.0080` | `100.0%` | `4.23` `[2.44, 6.02]` | `100.0%` `[100%, 100%]` | `7.6130h` / `100.0%` | `2.10×` / `3.79×` | **PARTIAL FAIL** (Cov PASS; MAE `2.10×`) |
| `seal_leakage` | `1.8811` | `100.0%` | `1.90` `[1.56, 2.24]` | `98.53%` `[97.2%, 99.9%]` | `2.1494h` / `100.0%` | `1.01×` / `1.14×` | **PASS** |

*Overall 10-seed `eval_live.py` aggregate (`results/live_metrics.json`):* Precision `0.9521`, Recall `0.9971`, F1 `0.9741`, FAR `0.0401`, Non-fault FAR `0.012917`, Pre-onset FPs `89`, Sensor-disruption asset alarms `31`, Lead time `40.04 h` (`[39.54, 40.53]`), RUL MAE `3.425 h` (`[2.85, 4.00]`), Coverage `92.88%` (`[89.4%, 96.3%]`).

### 2.2 Diagnosis Stability & Confidence Variation Across 9 Faults (`seed=42`)

| Fault Mode | Modes in Ticks `1..20` | First Detect Tick | Mode Flip Count (`1..20` / `20 post-detect`) | Distinct Confidences (`1..20` / `1..60`) | Conf. Range (`1..20`) |
|---|---:|---:|---:|---:|---|
| `bearing_wear` | `5` | `16` (`bearing_wear`) | `0` / `0` | `5` / `22` | `0.0256 – 0.9972` |
| `cavitation` | `6` | `15` (`cavitation`) | `0` / `0` | `6` / `25` | `0.4534 – 0.9957` |
| `overheating` | `9` | `12` (`overheating`) | `0` / `0` | `8` / `16` | `0.9891 – 0.9975` |
| `seal_leakage` | `8` | `13` (`seal_leakage`) | `0` / `0` | `6` / `14` | `0.9954 – 0.9975` |
| `suction_blockage` | `6` | `15` (`suction_blockage`) | `0` / `0` | `6` / `33` | `0.3983 – 0.9969` |
| `shaft_misalignment` | **`0`** | **`21`** (`shaft_misalignment`) | `0` / `0` | `0` / `35` | `null` (first `0.05+` at tick `21`) |
| `coupling_looseness` | `3` | `17` (`coupling_looseness`) | `0` / `0` | `2` / `20` | `0.0500 – 0.9786` |
| `volute_erosion` | `8` | `13` (`volute_erosion`) | `0` / `0` | `8` / `16` | `0.0571 – 0.9977` |
| `wear_ring_clearance` | `10` | `11` (`wear_ring_clearance`) | `0` / `0` | `9` / `23` | `0.0662 – 0.9974` |

### 2.3 Stress Tests (`S1–S7`), Robustness & Latency (`make stress` on fresh clone)

- `scripts/run_stress_tests.py`: **7/7 PASSED** (`S1`: bearing alert=True; `S2`: `rul_40h=19.8h`, `rul_50h=10.8h`, `index=0.8104`; `S3`: `quality=unknown`, `action=CHECK_SENSORS`; `S4`: `alerts=[]`; `S5`: `vib=stuck`, `temp=out_of_range`; `S6`: `old_timestamp_rejected=True`; `S7`: `load=1.608`, `extrapolating=True`, `peak=1.5`).
- `scripts/run_robustness_tests.py`: **5/6 PASSED, FAIL overall** (`total_runs=6`, `passed_runs=5`, `total_crashes=0`, `mean_flag_recall=0.9903`, `total_disruption_alarms=30`, `score=0.9118`, `all_passed=False`). *(Note: tracked `results/metrics_robustness.json` on disk was not overwritten by the script and still contains an older `all_passed: true` artifact.)*
- `scripts/benchmark_latency.py`: **ALL PASSED** (`sync_latency`: `count=100`, min `33.77 ms`, median `34.78 ms`, p95 **`36.05 ms`**, worst `81.20 ms` vs `1000 ms` target; `whatif_response`: `count=100`, median `24.23 ms`, p95 **`25.35 ms`**, worst `27.17 ms` vs `2000 ms` target).

### 2.4 Automated Test Suites on Fresh Clone

| Suite Command | Result | Raw Counts & Failures |
|---|---|---|
| `make test` (`tests/`) | **FAIL** | **74 tests run (`210.70 s`): 73 ok, 1 fail** (`tests/test_physical_pump.py::test_physical_scada_alias_units_load_inference_and_adaptation` raised alert on inferred-load post-adaptation window). |
| `make integration` (`tests/integration/`) | **FAIL** | **7 tests run (`30.75 s`): 6 ok, 1 fail** (`tests/integration/test_full_cycle.py::test_ingest_through_recommendation_and_review_cycle`, `false_alarms_per_day = 2.5109 != 0.0`). |
| `python3 -m unittest discover -s Backend/backend/tests -v` | **FAIL** | **41 discovered (`247.71 s`): 30 ok, 1 fail, 10 errors**: `test_unified_detector_windows.py::test_sensor_stuck_dropout_drift_produce_zero_asset_alarms` **failed** (`4 != 0` `sensor_drift` alarms on `seed=102`); 10 test modules require `pytest` (not installed in system Python). |
| `Backend/backend/tests/test_whatif_unified.py` | **PASS** | **2 tests (`10.44 s`): 2 ok, 0 fail** (verified after `optimizer_curve` fix in `twinforge_adapter.py`). |

### 2.5 Production Evidence Screenshots Re-Captured Live (`:5179` → `:8019`)

All PNGs in `submission/evidence/screenshots/` were captured from the live production `vite preview` build on `127.0.0.1:5179`:
- `dashboard.png`: Live healthy state (`TwinForgeAI`, `twinforge · AI/ML Engine`, `3/3` models, `9` components, `9` signals, 3D pump schematic).
- `judge_console.png`: Unlocked Judge Console drawer showing all 15 fault/baseline/sensor triggers, severity/onset/seed sliders, and Guided Tour controls.
- `bearing_wear_alert.png` & `alert_view.png`: Active `Scenario: Bearing wear` Warning state (`Bearing` 94% ALERT, `bearing wear` 84%, causal path `coupling -> shaft -> bearing -> impeller`, Decision Rail `$1,062` cost if ignored).
- `component_graph.png`: 9-node Causal Fault Trace highlighting `Coupling -> Shaft -> Bearing` with `Root cause: bearing`.
- `cavitation_alert.png`: Independent Browser B session running `Scenario: Cavitation` (`Impeller` 91% ALERT, `cavitation` 100%, `suction_pressure z=-2.20`, `vibration z=+2.95`).
- `whatif.png`: Counterfactual What-If (`+30% load`) showing risk/cost deltas, `Sensitivity band`, `Assumptions`, `PROJECTED FAILURE RISK & SENSITIVITY BAND (14 DAYS)`, and `OPTIMIZER CURVE (COST VS REPAIR TIME)`.
- `evidence_page.png`: Evidence & Ground-Truth Audit showing live episode metrics, A1/A2/A3 scorecard, 9-fault table, OOD & NASA IMS public bearing results, and S1–S7 stress badges.
- `replay_view.png`: Historical Bearing Failure (`72h`) replay computing `"warned 8 h earlier than the threshold alarm"` (`25.48 h` vs `33.48 h`).

---

## 3. Failed Checks & Root Causes (Reported Without Filtering)

1. **`bearing_wear` (and borderline `overheating`) live RUL MAE vs offline (Criterion 2):**
   - *Observed:* On 10 held-out seeds `eval_live.py`, `bearing_wear` live MAE is `4.50 h` (`76.54%` coverage) vs `1.53 h` offline (`2.93×`), and `overheating` live MAE is `4.23 h` (`100%` coverage) vs `2.01 h` offline (`2.10×`).
   - *Root Cause:* `TruthLog.mark_failed` fixed the missing `load_driven` thermal-trip ground-truth horizon on `overheating` (improving live MAE from `20.54 h` to `4.23 h` and coverage from `0.25%` to `100%`). Remaining gap comes from 30-sample batched evaluation steps (`0.5 h` cadence) causing the P25/conformal calibrator and Kalman filter to emit earlier conservative predictions over wider early-onset windows (`38.5 h`–`42 h` lead time vs shorter offline evaluation slices).
2. **`sensor_drift` pre-suppression asset alarms (`eval_live.py`, `test_unified_detector_windows.py`, `run_robustness_tests.py`):**
   - *Observed:* `test_sensor_stuck_dropout_drift_produce_zero_asset_alarms` failed (`4 != 0` `sensor_drift` asset alarms on `seed=102`); `eval_live.py` saw `31` `sensor_drift` false alarms across 10 seeds (`FAR = 0.0646`); `run_robustness_tests.py` failed `1/6` runs with `30` disruption alarms.
   - *Root Cause:* During initial slow linear sensor drift, one channel's residual triggers the multivariate anomaly detector for `~3–4` ticks before `diagnose_sensor_fault()` crosses its drift detection threshold and masks the faulty sensor channel. Once latched (`~tick 9`), residuals are masked cleanly (`0` Critical ticks, min health `0.946`).
3. **`shaft_misalignment` detection latency in ticks `1..20` (Criterion 7):**
   - *Observed:* `modes_first_20_count = 0` on `seed=42`; first diagnosis occurs cleanly at **`tick 21`** (`10.5 h`) with `0` mode flips afterward.
   - *Root Cause:* Config `fault_onset_h = 4.0 h` plus slow power-law initial growth leaves `shaft_misalignment` below persistent alarm threshold until `t = 10.5 h` (`tick 21`).
4. **`tests/test_physical_pump.py` & `tests/integration/test_full_cycle.py` (`make test` / `make integration`):**
   - *Observed:* `test_physical_scada_alias_units_load_inference_and_adaptation` (`73/74` pass) raised an alert on post-adaptation SCADA data; `test_ingest_through_recommendation_and_review_cycle` (`6/7` pass) saw `false_alarms_per_day = 2.51 != 0.0`.
   - *Root Cause:* Inferred hydraulic load (~`0.08` mean abs error) leaves small baseline residual bias triggering persistence alarms after `adapt_to_asset`, and transient pre-fault samples in the `run_scenario` episode raise false alarms before onset.
5. **10 backend test modules require `pytest`:**
   - *Observed:* `test_api_*.py`, `test_approval.py`, `test_config.py`, `test_pump_trip.py`, `test_robustness.py`, `test_sensor_disruption.py`, `test_storage.py` errored under `python3 -m unittest discover` with `ModuleNotFoundError: No module named 'pytest'`.

---

## 4. QA Bug Fixes Applied During Verification

Only verified bugs discovered during QA runs were patched:
1. `src/twinforge/anomaly/detector.py` (`causal_two_sided_cusum`): replaced per-element numpy scalar indexing with `.tolist()` + IEEE NaN check (`v != v`), cutting step latency by ~`150 ms/tick` without changing outputs (`test_anomaly` ok).
2. `src/twinforge/predict/state_space.py` (`KalmanDegradationFilter.filter_series`): throttled repeated `np.median(d2_buf)` updates from every `10` samples to every `60` samples (`test_predict` ok).
3. `Backend/backend/app/main.py`: set `OMP_NUM_THREADS=1` and `OPENBLAS_NUM_THREADS=1` at process import to eliminate thread oversubscription across `asyncio.to_thread` worker threads (bringing `GET /api/v2/state` p95 from `156.8 ms` to `49.31 ms` and `ingest_to_ws` p95 from `1562 ms` to `777.02 ms`).
4. `Backend/backend/app/services/simulated_engine.py` & `twinforge_adapter.py`: added `TruthLog.mark_failed()` for `load_driven` thermal trips (`overheating`) so ground-truth RUL aligns with actual thermal trip time (`18.5 h` on `seed=42`) instead of nominal `48 h`.
5. `Backend/backend/app/services/twinforge_adapter.py` (`TwinForgeAdapter.whatif`): forwarded missing `"optimizer_curve": sim.get("optimizer_curve")` so `GET/POST /api/whatif`, `test_whatif_unified.py`, and `WhatIf.jsx` render the cost-vs-repair-time optimizer curve.
