# Technical Explanation — TwinForgeAI (`GITACVPS002`)

> **Generated deterministically** by `scripts/generate_submission_docs.py` directly from `config/*.yaml`, `models/*.json`, `src/twinforge/anomaly/failure_rules.py`, and `results/*.json` (`generated_at_utc = 2026-12-29T08:41:29.278550+00:00`). Do not edit numbers by hand.

## 1. Selected Asset & Complete Signal Ontology

- **Asset ID**: `centrifugal_pump_01` (`centrifugal_water_pump`), sampling interval `60 s`
- **Components (9)**: `motor`, `coupling`, `shaft`, `bearing`, `impeller`, `volute_casing`, `wear_rings`, `mechanical_seal`, `suction_line`
- **Operating Context Signals (2)**: `load` (`pu`), `ambient_temp` (`degC`)
- **Health Signals (9)**: `vibration` (`mm/s`), `bearing_temp` (`degC`), `motor_temp` (`degC`), `suction_pressure` (`bar`), `discharge_pressure` (`bar`), `flow_rate` (`m3/h`), `rpm` (`rev/min`), `motor_current` (`A`), `seal_leakage` (`mL/min`)
- **Total Signals**: `11` (`2` context + `9` health)
- **Failure Modes Modeled (9)**: 9 single-fault pump signatures plus `multi_fault` and open-set `unknown_fault` detection

### Signal Operating Ranges & Functional Limits (`config/asset_profile.yaml`)

| Signal | Unit | Valid Range | Functional Limit (`limit_delta`) | Source / Assumption |
| --- | --- | --- | --- | --- |
| `load` | `pu` | 0.0..1.5 | N/A (abs) | Operating envelope (ASSUMPTION: normalized demand / valve opening) |
| `ambient_temp` | `degC` | -10..55 | N/A (abs) | Plant ambient operating envelope (ASSUMPTION) |
| `vibration` | `mm/s` | 0..40 | 3.0 (high) | ISO 10816-3 / ISO 20816-3 Zone B-C RMS velocity threshold (ASSUMPTION for delta) |
| `bearing_temp` | `degC` | 0..150 | 15.0 (high) | Rolling-element bearing thermal rise limit (ASSUMPTION) |
| `motor_temp` | `degC` | 0..180 | 20.0 (high) | IEC 60034-1 / NEMA MG 1 Class B/F thermal rise allowance (ASSUMPTION for delta) |
| `suction_pressure` | `bar` | 0..10 | 1.0 (low) | NPSH suction pressure drop limit (ASSUMPTION) |
| `discharge_pressure` | `bar` | 0..25 | 1.8 (low) | Centrifugal head loss limit (ASSUMPTION) |
| `flow_rate` | `m3/h` | 0..250 | 20.0 (low) | Rated pump curve deviation limit (ASSUMPTION) |
| `rpm` | `rev/min` | 0..3000 | 150.0 (abs) | 4-pole 50 Hz induction motor speed envelope (ASSUMPTION for delta) |
| `motor_current` | `A` | 0..60 | 6.0 (high) | Motor overload current deviation limit (ASSUMPTION) |
| `seal_leakage` | `mL/min` | 0..100 | 15.0 (high) | API 610 / mechanical seal leakage limit (ASSUMPTION) |

## 2. End-to-End Architecture & Truth Separation

Each `60 s` telemetry batch flows strictly causally through `src/twinforge/engine.py`:

1. **Ingest & Truth Stripping** (`ingest/schema.py`, `ingest/loader_csv.py`): Enforces monotonically newer timestamps (rejects stale/out-of-order rows) and strips ground-truth columns (`damage`, `fault`, `failed`) before any model or pipeline step sees telemetry.
2. **Causal Preprocess & Quality Flags** (`preprocess/align.py`, `validate.py`, `quality_flags.py`): Backward-only alignment onto a `60 s` grid with zero look-ahead; flags `missing`, `stuck` (`stuck_count = 8`), and `out_of_range` samples.
3. **State Estimation & Baseline** (`state/baseline.py`, `state/residuals.py`): Fits per-signal `RidgeCV` (auto-tuned regularization across `alpha` candidates starting at `0.001`, standardized via `StandardScaler`) on **8 physics-informed features** (`load`, `load2`, `load3`, `load_pow13`, `load_hinge_07`, `load_hinge_09`, `ambient_temp`, `load_x_ambient`) using healthy runs only (`train_seeds = [1, 2, 3]`, `17,280` rows, `load_range = [0.2647, 1.3533] pu`, `ambient_range = [15.05, 40.97] degC`). Also fits a **Ledoit-Wolf** residual covariance/precision matrix for multivariate scoring. Per-signal residual spread sigma is estimated on held-out healthy validation `seed = 101` (`2,880` rows).
4. **Anomaly Detection, Sensor Isolation & Fault Diagnosis** (`anomaly/detector.py`, `sensor_fault.py`, `classifier.py`, `failure_rules.py`, `diagnose.py`, `causal.py`):
   - **Active detector (`method = mahalanobis`)**: Combines **Ledoit-Wolf Mahalanobis** distance with a chi-square quantile threshold (`target_false_alarm_rate = 3e-05`, `arl_target = 10000`), per-signal **causal EWMA** (`ewma_alpha = 0.15`, `innovation_clip = 6.0`), bounded **two-sided CUSUM** (`cusum_k = 0.75`), trailing median smoothing (`smooth = 10`), volatility excess term, and persistence gating (`persist = 4`, `z_alert = 4.0`).
   - **Sensor-fault safety gate (`sensor_fault.py`)**: Isolates `missing`, `stuck`, `out_of_range`, spiking, and uncorroborated single-channel `drift` channels before asset alerts are finalized; masks faulty sensor residuals to `NaN` so dead/drifting sensors produce `unknown` / `reduced` quality and `CHECK_SENSORS`, never healthy or Critical asset alerts.
   - **9-mode fault classifier & causal graph**: Uses a **temperature-scaled** (`T = 1.9336`) `HistGradientBoostingClassifier` trained on `1,960` fault samples (validation accuracy `98.97%`, calibrated top-class Brier `0.00908`, held-out ECE `0.00776`) with **Mahalanobis open-set detection** (`threshold = 4.5` flagging novel faults as `unknown_fault`), paired with **9 signed directional failure signatures**, `DiagnosisHysteresis` stability filtering, and upstream-first `ComponentGraph` root-cause filtering.
5. **Degradation & Actual Runtime RUL Forecaster** (`predict/trend.py`, `predict/forecaster.py`, `predict/state_space.py`, `predict/calibration.py`):
   - **Degradation index**: `D_c(t) = median_30(max_s dev_s(t) / limit_delta_s)` (`min_periods = 10`), where `D = 0` is expected healthy behaviour and `D = 1.0` is the stated functional limit (`onset_damage_threshold = 0.05`).
   - **What actually runs in production (`RULForecaster` loaded from `models/rul_forecaster.joblib`)**:
     - First, a **Theil-Sen trend gate** (`window = 240` samples, `min_samples = 60`, `min_index = 0.15`, `90%` autocorrelation-adjusted slope CI) checks for a sustained positive degradation trend and supplies `rate_per_h` for what-if projections. When healthy (`D < 0.15`) or non-degrading (`slope <= 0`), the API returns `null` RUL bounds with explicit `reason` (`"healthy"` / `"no_trend"`), never a fabricated `nominal_life * health` placeholder.
     - When degrading and `rul_forecaster.joblib` is loaded (the default runtime path for `centrifugal_pump_01`), `trend.forecast()` invokes **`RULForecaster`**, a **27-feature causal ensemble** combining:
       1. A **2-state local-linear-trend Kalman filter** (`[level, rate_per_h]`, causal running MAD noise estimate, `ensemble_kf_weight = 0.1`).
       2. Four **`HistGradientBoostingRegressor` quantile models** (`max_iter=250`, `max_depth=6`, `lr=0.05`): asymmetric point quantile **`q = 0.38`** (penalizing optimistic late errors more heavily), conservative decision quantile **`p20`** (`0.20`), and interval bounds (`0.05` / `0.95`).
       3. **Conformalized Quantile Regression (CQR)** calibration (`cqr_confidence = 0.92`, `cqr_scale = 0.2315`) producing finite-sample-adjusted `[rul_low_h, rul_high_h]`.
       4. **`ConformalRiskCalibrator`** (`risk_calibration = conformal`) outputting calibrated `24 h` failure probability `risk_in_horizon`.
     - *Fallback only*: If no pre-trained `rul_forecaster.joblib` is present, `trend.forecast()` falls back to a `0.70 / 0.30` blend of `Theil-Sen` and `KalmanDegradationFilter`. (Note: `config/model_config.yaml` retains legacy `forecast.method: theilsen` metadata; the live model artifact is `RULForecaster` documented in `models/forecast_params.json` and `models/manifest.json`.)
6. **Digital Twin State & Storage** (`twin/model.py`, `graph.py`, `state_history.py`, `storage/db.py`): Maintains per-component health, index, anomaly score, role (`root_cause`, `downstream`, `healthy`), data quality, and SQLite audit persistence.
7. **Copy-Only What-If Counterfactuals** (`whatif/scenario.py`, `levers.py`, `acceleration.py`, `compare.py`): Operates strictly on a deep copy of `TwinState.snapshot()` — live state is never mutated. Applies the stated acceleration law `rate(load_factor, dT) = rate_0 * load_factor^3.0 * max(0, 1 + 0.02 * dT_ambient)`, sweeps a 9-case sensitivity band (`load_exponent in {2, 3, 4}`, `ambient_rate_per_degC in {0.01, 0.02, 0.03}`), and flags `extrapolating = true` outside the calibrated envelope.
8. **Decision Engine & Human Review** (`decide/rules.py`, `optimizer.py`, `recommend.py`, `human_review.py`): Evaluates ordered rules `CHECK_SENSORS` -> `REDUCE_LOAD_AND_REPAIR_NOW` -> `SCHEDULE_REPAIR` -> `INSPECT` -> `CONTINUE_OPERATION` using cost weights (`inspect = 1`, `repair = 5`, `failure = 50`, `lead_time_h = 12`, `planned_repair_h = 4.0`, `unplanned_failure_h = 24.0`). Every recommendation defaults to `pending_engineer_review` requiring engineer `approve, reject, modify`.

## 3. Component Dependency Graph & All 9 Pump Failure Modes

### Component Topology (`config/asset_profile.yaml`)

| Component | Monitored Signals | Feeds (Downstream) |
| --- | --- | --- |
| `motor` | `motor_temp`, `motor_current`, `rpm` | `coupling` |
| `coupling` | `vibration`, `rpm` | `shaft` |
| `shaft` | `vibration`, `rpm` | `bearing`, `impeller`, `mechanical_seal` |
| `bearing` | `vibration`, `bearing_temp` | terminal |
| `impeller` | `suction_pressure`, `discharge_pressure`, `flow_rate`, `vibration` | `volute_casing`, `wear_rings` |
| `volute_casing` | `discharge_pressure`, `flow_rate` | terminal |
| `wear_rings` | `flow_rate`, `discharge_pressure`, `rpm` | terminal |
| `mechanical_seal` | `discharge_pressure`, `flow_rate`, `seal_leakage` | terminal |
| `suction_line` | `suction_pressure`, `flow_rate` | `impeller` |

### Signed Directional Failure Signatures (`src/twinforge/anomaly/failure_rules.py`)

| # | Failure Mode | Target Component | Signed Signal Pattern |
| ---: | --- | --- | --- |
| 1 | `bearing_wear` | `bearing` | vibration (+), bearing_temp (+), rpm (steady), suction_pressure (steady) |
| 2 | `cavitation` | `impeller` | suction_pressure (-), vibration (+), flow_rate (-), discharge_pressure (-) |
| 3 | `overheating` | `motor` | motor_temp (+), motor_current (+) |
| 4 | `seal_leakage` | `mechanical_seal` | seal_leakage (+), discharge_pressure (-), flow_rate (-) |
| 5 | `suction_blockage` | `suction_line` | suction_pressure (-), flow_rate (-), vibration (steady) |
| 6 | `shaft_misalignment` | `shaft` | vibration (+), rpm (-), bearing_temp (steady), suction_pressure (steady) |
| 7 | `wear_ring_clearance` | `wear_rings` | flow_rate (-), discharge_pressure (-), rpm (steady), seal_leakage (steady) |
| 8 | `coupling_looseness` | `coupling` | vibration (+), bearing_temp (steady), suction_pressure (steady), flow_rate (steady) |
| 9 | `volute_erosion` | `volute_casing` | discharge_pressure (-), flow_rate (-), vibration (steady), seal_leakage (steady) |

## 4. Serialized Model Artifacts (`models/manifest.json`)

| Artifact | SHA-256 Prefix | Size | Format |
| --- | --- | ---: | --- |
| `baseline_ridge.joblib` | `707c8654ba80` | 11,451 B | `joblib` |
| `fault_classifier.joblib` | `d617548dec83` | 1,860,422 B | `joblib` |
| `rul_forecaster.joblib` | `ce5f452a308b` | 3,516,609 B | `joblib` |

- **Data split**: `train_seeds = [1, 2, 3]` (`17,280` healthy rows), `validation_seed = 101` (`2,880` healthy rows), `heldout_test_used = False`, `truth_used_in_training = False`.
- **RUL forecaster validation**: `rul_train_samples = 6,930`, `rul_val_samples = 3,456`, `rul_val_mae_h = 2.6333 h`, `rul_val_cqr_coverage = 89.29%`.
- **Integrity & recovery**: `twinforge.utils.model_io.safe_joblib_load` verifies SHA-256 and library versions (`python 3.12.3`, `scikit-learn 1.5.1`, `numpy 1.26.4`); recovery command: `python scripts/train_all.py --skip-data`.

## 5. Limitations, Domain Shift & Assumptions

1. **Synthetic training & validation data**: All training (`seeds [1, 2, 3]`), validation (`seed 101`), and held-out benchmark runs are generated from physics-based centrifugal pump affinity and thermal equations (`src/twinforge/simulate/pump_model.py`, `generator.py`) with randomized +/-15% per-run fault parameters. Real plant SCADA telemetry contains unmodeled harmonics, fouling, valve transients, and non-Gaussian sensor noise that are noisier than synthetic runs.
2. **Shifted-physics (OOD) generalization — zero-shot vs. healthy-window calibration** (`results/metrics_ood.json`, `120` episodes = `20` seeds/regime x 6 shifted-physics regimes across all `9` fault modes, 1,000-bootstrap 95% CIs):
   - **Zero-shot (no asset adaptation)**: healthy false-alarm rate **`93.0%` [89.9, 95.4]**, precision **`58.9%`**, recall **`93.6%`**, delay **`40.67 min`**, RUL MAE **`4.75 h`**, 90% CQR coverage **`75.9%`**, localization accuracy **`79.2%`**. Unadapted models trigger heavy false alarms under noise scaling, sensor bias, or shifted operating regimes.
   - **Calibrated (`Engine.calibrate` on a disjoint stationary healthy window)**: healthy FAR drops to **`0.0%` [0.0, 0.0]**, precision rises to **`99.0%`**, recall **`88.8%`**, delay **`141.80 min`**, RUL MAE drops to **`3.13 h`**, 90% CQR coverage reaches **`82.0%`**, and localization rises to **`85.8%`**.
   - **Calibration validator under contamination** (rejected vs. accepted windows):

| Contamination Condition | Refused? | Validator Reason | If Forced: Healthy FAR | Forced Precision | Forced Recall |
| --- | --- | --- | ---: | ---: | ---: |
| `active_fault_bearing_wear` | YES | Calibration refused: non-stationary or faulty calibration window (vibration shifted 0.88σ across window; bearing_temp shifted 0.89σ across window; drift on vibration (trend_z=31.68); drift on bearing_temp (trend_z=28.28)). | 0.0% | N/A | 0.0% |
| `sensor_drift_bearing_temp` | YES | Calibration refused: non-stationary or faulty calibration window (bearing_temp shifted 0.90σ across window; drift on bearing_temp (trend_z=25.86)). | 0.0% | N/A | 0.0% |
| `sensor_stuck_vibration` | YES | Calibration refused: sensor quality problems detected in vibration ({'stuck': 1593}). | 0.0% | 98.9% | 98.8% |
| `sensor_dropout_flow_rate` | YES | Calibration refused: sensor quality problems detected in flow_rate ({'missing': 1000}). | 0.0% | 98.9% | 98.8% |
| `static_sensor_bias_ood` | NO | Accepted stationary window | 0.0% | 97.7% | 100.0% |
| `insufficient_load_span` | NO | Accepted stationary window | 20.8% | 84.4% | 100.0% |

   Note: `insufficient_load_span` guard status: `NOT REFUSED` (`20.8%` healthy FAR if forced on a narrow-load window).
3. **Public run-to-failure dataset coverage — NASA IMS Bearing Set 2 (Bearing 1)** (`results/metrics_public_bearing.json`, `982` snapshots at `10 min` intervals over `163.5 h`, **no retraining**): earliest warning at `2004-02-16 13:22:39` (`64.67 h` before failure), overall RUL MAE **`7.74 h [3.05, 12.92]`** (`n = 9`), late-horizon (`<= 24 h`) MAE **`5.56 h [2.51, 9.03]`**, **90% interval coverage `62.9% [45.7, 80.0]` -> `94.4% [83.3, 100.0]`** (`48.6%` withheld as `RUL not reliable`; `25.7%` lower-bound/trend beyond training horizon). Limitations: NASA IMS Set 2 logs 10-minute vibration snapshots on a constant-load (6,000 lbs, 2,000 rpm) shaft bearing rig and lacks temperature, pressure, flow, and current sensors; unobserved channels remain missing ('reduced' quality). Without retraining on 164-hour trajectories, the out-of-envelope score detects missing channels, oscillatory jumps, and long horizons (>40h): long-horizon points emit conservative lower bounds or trend rates, moderately elevated OOD steps widen intervals via the validation rule, and severe multi-axis OOD jumps withhold RUL as 'RUL not reliable'.
4. **Assumed what-if laws & dimensionless cost/limit weights**: What-if acceleration parameters (`load_factor^3.0`, `2%/degC` ambient delta), functional deviation limit `D = 1.0`, and maintenance cost units (`inspect = 1`, `repair = 5`, `failure = 50`) are **explicit engineering assumptions**, not learned causal laws or currency amounts. They must be recalibrated on real plant failure logs before deployment.
5. **Known runtime caveats**: See `results/final_verification.md` and `docs/performance_evidence.md` for honest reporting of pre-suppression `sensor_drift` alarms during slow initial drift buildup, `bearing_wear` / `overheating` live-vs-offline RUL MAE gap, and `shaft_misalignment` detection latency on `seed=42`.
6. **Abrupt step shocks & safety scope**: Data-driven causal trend extrapolation cannot predict sudden unheralded mechanical shocks before onset; all recommendations require human engineer review (`pending_engineer_review`).
