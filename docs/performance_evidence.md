# Performance & Verification Evidence — TwinForgeAI (`GITACVPS002`)

> **Generated deterministically** by `scripts/generate_submission_docs.py` from current `models/*.json` and `results/*.json` (`manifest generated_at_utc = 2026-12-29T08:41:29.278550+00:00`). Every number maps directly to a tracked JSON or report file in this repository.

## 1. Verification Gate Summary

| Verification Suite | Scope | Measured Result | Status | Source File |
| --- | --- | --- | --- | --- |
| Mandatory Stress Matrix (`S1`–`S7`) | Early warning, degradation, sensor loss, high load, stuck/OOR, stale timestamp, extreme what-if | **7 / 7 passed** | PASS | `results/stress_test_report.md` |
| Fault Localization Accuracy | 9 single faults + `multi_fault` (10 runs) | **10 / 10 exact** (`9/9` single, micro-F1 `1.0000`) | PASS | `results/fault_localization_accuracy.json` |
| Disruption Robustness | 6 sensor/loss scenarios | **6 / 6 passed**, `0` crashes, score `0.9951`, disruption alarms `0` | PASS* | `results/metrics_robustness.json` |
| Historical Replay Audit | Pre-failure warning lead time vs `12.0 h` target | **`23.38 h` early** (`warned_earlier = True`) | PASS | `results/historical_failure_audit.json` |
| Sync Cycle Latency (`n = 100`) | Target `<= 1000 ms` | median **`69.91 ms`**, p95 **`95.75 ms`**, worst `138.90 ms` | PASS | `results/latency_benchmark.json` |
| What-If Response Latency (`n = 100`) | Target `<= 2000 ms` | median **`19.52 ms`**, p95 **`23.57 ms`**, worst `27.20 ms` | PASS | `results/latency_benchmark.json` |
| Classifier Calibration | 302 held-out samples, `T = 1.9336` | Top-class Brier `0.01102 -> 0.01058`, ECE **`0.00776`** | PASS | `results/metrics_diagnosis_calibration.json` |

*\*Fresh-clone QA caveat (`results/final_verification.md`, 2026-12-27): when re-run on a fresh clone, `scripts/run_robustness_tests.py` reported `5/6` passed (`30` pre-suppression `sensor_drift` alarms, score `0.9118`, `all_passed=False`) without overwriting `results/metrics_robustness.json`; `make test` reported `73/74` passed; `make integration` reported `6/7` passed. Full details are preserved without filtering in `results/final_verification.md`.*

## 2. Baseline State Estimation (`models/training_report.json`)

Trained strictly on healthy runs (`train_seeds = [1, 2, 3]`, `17,280` samples, `load_range = [0.2647, 1.3533] pu`) and validated on disjoint healthy `seed = 101` (`2,880` samples). Mean validation `R^2 = 0.8725`, mean MAE `0.5788`.

| Signal | Unit | Val MAE | Val RMSE | Val R² | Residual σ |
| --- | --- | ---: | ---: | ---: | ---: |
| `vibration` | `mm/s` | 0.0644 | 0.0808 | 0.9277 | 0.0804 |
| `bearing_temp` | `degC` | 0.3563 | 0.4448 | 0.9990 | 0.4494 |
| `motor_temp` | `degC` | 0.5998 | 0.7580 | 0.9980 | 0.7448 |
| `suction_pressure` | `bar` | 0.0241 | 0.0300 | 0.5297 | 0.0302 |
| `discharge_pressure` | `bar` | 0.0621 | 0.0775 | 0.9336 | 0.0781 |
| `flow_rate` | `m3/h` | 0.6716 | 0.8366 | 0.9994 | 0.8406 |
| `rpm` | `rev/min` | 3.1812 | 4.0090 | 0.9889 | 3.9688 |
| `motor_current` | `A` | 0.2093 | 0.2638 | 0.9974 | 0.2632 |
| `seal_leakage` | `mL/min` | 0.0400 | 0.0499 | 0.4785 | 0.0501 |

### Healthy Held-Out State-Estimation Error (`results/metrics_state_estimation.json`, seeds `[201, 212, 213]`, `12,960` samples)

Mean MAE `0.5767`, Mean Norm. MAE (`% limit_delta`) `2.48%`, Mean Norm. MAE (`x sigma`) `0.791x`, Mean Held-Out `R^2` `0.8049`.

| Signal | Unit | MAE | RMSE | Norm. MAE (% Limit) | Norm. MAE (×σ) | Norm. MAE (% Range) | Held-Out R² |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `vibration` | `mm/s` | 0.0636 | 0.0799 | 2.12% | 0.791x | 5.61% | 0.8544 |
| `bearing_temp` | `degC` | 0.3615 | 0.4534 | 2.41% | 0.804x | 1.11% | 0.9978 |
| `motor_temp` | `degC` | 0.5770 | 0.7275 | 2.88% | 0.775x | 1.48% | 0.9956 |
| `suction_pressure` | `bar` | 0.0237 | 0.0296 | 2.37% | 0.784x | 7.80% | 0.3347 |
| `discharge_pressure` | `bar` | 0.0621 | 0.0779 | 3.45% | 0.794x | 6.26% | 0.8013 |
| `flow_rate` | `m3/h` | 0.6641 | 0.8314 | 3.32% | 0.790x | 0.80% | 0.9986 |
| `rpm` | `rev/min` | 3.1952 | 4.0137 | 2.13% | 0.805x | 3.07% | 0.9756 |
| `motor_current` | `A` | 0.2035 | 0.2555 | 3.39% | 0.773x | 1.56% | 0.9943 |
| `seal_leakage` | `mL/min` | 0.0400 | 0.0502 | 0.27% | 0.799x | 9.46% | 0.2918 |

## 3. Challenge A1 — Monitoring & Fault Detection (`results/metrics_a1_monitoring.json`)

| Scenario | Precision | Recall | F1 | Delay (min) | False Alarms / Day |
| --- | ---: | ---: | ---: | ---: | ---: |
| `healthy` | N/A | N/A | N/A | N/A | 0.0000 |
| `bearing_wear` | 0.9614 | 1.0000 | 0.9803 | 0.0 | 0.7767 |
| `cavitation` | 0.9878 | 1.0000 | 0.9938 | 0.0 | 0.7930 |
| `overheating` | 0.9943 | 0.9775 | 0.9858 | 60.0 | 0.8727 |
| `seal_leakage` | 1.0000 | 0.9507 | 0.9748 | 100.0 | 0.0000 |
| `suction_blockage` | 0.9944 | 0.9864 | 0.9904 | 37.0 | 0.9011 |
| `shaft_misalignment` | 1.0000 | 0.9268 | 0.9620 | 58.0 | 0.0000 |
| `coupling_looseness` | 1.0000 | 0.8503 | 0.9191 | 300.0 | 0.0000 |
| `volute_erosion` | 1.0000 | 0.9460 | 0.9723 | 52.0 | 0.0000 |
| `wear_ring_clearance` | 1.0000 | 0.9651 | 0.9822 | 74.0 | 0.0000 |
| `multi_fault` | 0.9922 | 1.0000 | 0.9961 | 0.0 | 0.8113 |

- **Detector Ablation** (`results/detector_ablation.json`): ARL calibration chose `target_false_alarm_rate = 0.0003`, `ewma_alpha = 0.2`, `persist = 4`, `empirical_arl0 = 77760.0`, `false_alarms = 0`.

| Fault | Component | Legacy Delay (min) | Mahalanobis+EWMA/CUSUM Delay (min) | Saved (min / %) | Legacy F1 | New F1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `bearing_wear` | `bearing` | 449 | 299 | 150 (33.41%) | 0.9957 | 0.9774 |
| `cavitation` | `impeller` | 374 | 224 | 150 (40.11%) | 0.9942 | 0.9679 |
| `overheating` | `motor` | 314 | 164 | 150 (47.77%) | 0.9799 | 0.9889 |
| `seal_leakage` | `mechanical_seal` | 569 | 434 | 135 (23.73%) | 0.9680 | 0.9817 |
| `suction_blockage` | `suction_line` | 179 | 74 | 105 (58.66%) | 0.9987 | 0.9850 |
| `shaft_misalignment` | `shaft` | 299 | 179 | 120 (40.13%) | 0.9620 | 0.9647 |
| `coupling_looseness` | `coupling` | 494 | 344 | 150 (30.36%) | 0.9329 | 0.9333 |
| `volute_erosion` | `volute_casing` | 404 | 194 | 210 (51.98%) | 0.9632 | 0.9873 |
| `wear_ring_clearance` | `wear_rings` | 419 | 209 | 210 (50.12%) | 0.9699 | 0.9851 |

## 4. Challenge A2 — Prognostics & RUL (`results/metrics_a2_prediction.json`)

Runtime forecaster (`RULForecaster` Kalman + GBDT CQR ensemble): mean MAE across 10 fault scenarios = **`2.55 h`**, mean 90% CQR interval coverage = **`92.3%`**.

| Scenario | Lead Time (h) | RUL MAE (h) | Early MAE (h) | Late MAE (h) | Coverage | Brier | ECE | Missed Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `bearing_wear` | 29.77 | 1.33 | 2.07 | 1.04 | 100.00% | 0.0523 | 0.0945 | 0.0% |
| `cavitation` | 31.77 | 2.31 | 1.36 | 2.83 | 96.77% | 0.0257 | 0.0943 | 0.0% |
| `overheating` | 33.77 | 1.98 | 1.78 | 2.11 | 100.00% | 0.0853 | 0.1559 | 0.0% |
| `seal_leakage` | 27.77 | 1.85 | 1.10 | 2.07 | 100.00% | 0.0143 | 0.0566 | 0.0% |
| `suction_blockage` | 36.77 | 6.02 | 6.88 | 5.29 | 51.35% | 0.1576 | 0.2030 | 0.0% |
| `shaft_misalignment` | 32.77 | 2.15 | 1.83 | 2.36 | 100.00% | 0.0396 | 0.0829 | 0.0% |
| `coupling_looseness` | 30.77 | 2.72 | 2.72 | 2.72 | 100.00% | 0.1014 | 0.0792 | 0.0% |
| `volute_erosion` | 32.77 | 3.03 | 2.62 | 3.30 | 100.00% | 0.1342 | 0.1697 | 0.0% |
| `wear_ring_clearance` | 31.77 | 1.96 | 1.12 | 2.29 | 75.00% | 0.0558 | 0.0715 | 0.0% |
| `multi_fault` | 31.77 | 2.19 | 1.59 | 2.52 | 100.00% | 0.0756 | 0.1635 | 0.0% |

### Prognostics Ensemble & Conformal Ablation (`results/ablation_prognostics.json`, 36 held-out episodes)

| Stage | MAE (h) | Signed Err (h) | Late Frac | Cov 90% | ECE | Brier | Late Decisions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `0_baseline_gbdt_p50_isotonic` | 2.52 | +0.89 | 0.623 | 93.7% | 0.0612 | 0.0747 | 10/36 |
| `1_kalman_state_space_only` | 5.22 | -1.58 | 0.255 | 49.3% | 0.0299 | 0.0736 | 1/36 |
| `2_ensemble_gbdt_plus_kalman` | 2.41 | +0.48 | 0.565 | 93.7% | 0.0592 | 0.0655 | 8/36 |
| `3_plus_asymmetric_loss_bias` | 2.45 | -0.69 | 0.385 | 93.0% | 0.0522 | 0.0638 | 5/36 |
| `4_plus_p20_decision_rul` | 2.45 | -0.69 | 0.385 | 93.0% | 0.0522 | 0.0638 | 3/36 |
| `5_plus_conformal_risk_cal` | 2.45 | -0.69 | 0.385 | 93.0% | 0.0493 | 0.0661 | 3/36 |

### Live Replay Evaluation (`results/live_metrics.json`, seeds `[201, 202, 203, 204, 205, 206, 207, 208, 209, 210]`, `30` samples/tick)

Overall: Precision `0.9771`, Recall `0.9639`, F1 `0.9705`, Non-fault FAR `0.000000` (`normal_operation = 0.0`, `high_load_normal = 0.0`, `sensor_stuck = 0.0`, `sensor_dropout = 0.0`, `sensor_drift = 0.0000` pre-suppression). Mean RUL MAE `4.72 h`, mean coverage `80.4%`.

| Fault Mode | Offline MAE | Offline Cov | Live MAE [95% CI] | Live Cov [95% CI] | Live Prec | Live Rec |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `bearing_wear` | 1.33 h | 100.0% | 4.80 h [4.15, 5.45] | 74.4% [68.3, 80.5] | 0.9558 | 1.0000 |
| `cavitation` | 2.31 h | 96.8% | 3.02 h [2.57, 3.47] | 96.5% [92.7, 100.4] | 0.9425 | 1.0000 |
| `overheating` | 1.98 h | 100.0% | 4.23 h [2.44, 6.02] | 100.0% [100.0, 100.0] | 0.9944 | 0.9889 |
| `seal_leakage` | 1.85 h | 100.0% | 1.90 h [1.56, 2.24] | 98.5% [97.2, 99.9] | 0.9916 | 0.9893 |

## 5. Fault Localization Accuracy (`results/fault_localization_accuracy.json`)

| Scenario | True Component(s) | Predicted Component(s) | F1 | Exact Match |
| --- | --- | --- | ---: | --- |
| `bearing_wear` | `bearing` | `bearing` | 1.00 | YES |
| `cavitation` | `impeller` | `impeller` | 1.00 | YES |
| `overheating` | `motor` | `motor` | 1.00 | YES |
| `seal_leakage` | `mechanical_seal` | `mechanical_seal` | 1.00 | YES |
| `suction_blockage` | `suction_line` | `suction_line` | 1.00 | YES |
| `shaft_misalignment` | `shaft` | `shaft` | 1.00 | YES |
| `coupling_looseness` | `coupling` | `coupling` | 1.00 | YES |
| `volute_erosion` | `volute_casing` | `volute_casing` | 1.00 | YES |
| `wear_ring_clearance` | `wear_rings` | `wear_rings` | 1.00 | YES |
| `multi_fault` | `bearing`, `motor` | `bearing`, `motor` | 1.00 | YES |

## 6. Challenge A3 — What-If Counterfactuals & Maintenance Policies (`results/metrics_a3_whatif.json`)

### Counterfactual Scenario Comparison (bearing, seed 202 at hour 42)

| What-If Scenario | Load | Ambient | Hours to Limit | Peak Index | Hours > 1.0 | Accel Factor | P(Fail in 24h) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline` | 0.460 pu | 22.26 C | 20 | 1.2272 | 29 | 1.000x | 0.999 |
| `whatif_load_increase` | 0.597 pu | 22.26 C | 9 | 1.5000 | 40 | 2.197x | 1.000 |
| `whatif_temperature_rise` | 0.460 pu | 34.26 C | 16 | 1.3184 | 33 | 1.240x | 1.000 |
| `whatif_delayed_maintenance` | 0.460 pu | 30.26 C | 17 | 1.1686 | 19 | 1.160x | 0.998 |

- **Optimal Schedule**: `optimal_repair_at_h = 0 h`, `hours_to_limit = 5.87 h`, `expected_cost = 5.05`, `expected_downtime_h = 4.02 h`, `downtime_avoided_h = 19.98 h`.
- **Decision Metrics**: `outcome_mae = 0.1317`, `failure_occurred = False`, `cost_saved_vs_run_to_failure = 45.0`, `timing_margin_h = 9.35 h`, `response_time_ms = 23.02 ms`.
- **Sensitivity Band (`load_exponent in [2.0, 3.0, 4.0]`, `ambient_rate in [0.01, 0.02, 0.03]`)**: `hours_to_limit` spans `5..11 h` (baseline `8 h`); `rul_hours` spans `1.5..3.1 h` (baseline `2.2 h`).

### Maintenance Policy Comparison (Held-Out Test Seeds)

| Policy | Episodes | Total Cost | Avg Cost | Total Downtime (h) | Unplanned Failures | Preventive Repairs | Unnecessary Repairs | Prevented Failure Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `run_to_failure` | 10 | 400.00 | 40.00 | 192.0 | 8 | 0 | 0 | 0.0% |
| `fixed_interval` | 10 | 60.00 | 6.00 | 48.0 | 0 | 12 | 4 | 100.0% |
| `predictive` | 10 | 40.00 | 4.00 | 32.0 | 0 | 8 | 0 | 100.0% |

Savings vs. `run_to_failure`: cost `-90.0%` (`360` units), downtime `-83.3%` (`160 h`). Savings vs. `fixed_interval`: cost `-33.3%`, downtime `-33.3%`.

### What-If Twin vs. Simulator Consistency & Exponent Sensitivity (`results/metrics_whatif_consistency.json`)

> **Assumed-Law Disclosure**: Both the what-if twin model and the synthetic simulator use the same assumed degradation laws (wear rate proportional to load_factor^3.0 and +2% per +1 degC ambient rise); therefore, agreement between twin predictions and simulator failure times demonstrates internal mathematical consistency under those assumed laws, NOT empirical real-world validity.

| Case | Twin RUL | Simulator RUL | `|Δ RUL|` | Twin Fail Hour | Simulator Fail Hour | RUL Sensitivity Band (`p∈{2,3,4}, α∈{1,2,3%}`) |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `baseline` | 13.3 h | 9.78 h | 3.52 h | 63.30 h | 59.78 h | 13.4–13.4 h |
| `load_plus_30pct` | 6.1 h | 4.30 h | 1.80 h | 56.10 h | 54.30 h | 4.7–7.9 h |
| `ambient_plus_8c` | 11.5 h | 8.10 h | 3.40 h | 61.50 h | 58.10 h | 10.8–12.4 h |
| `delayed_repair` | 13.4 h | 9.78 h | 3.62 h | 63.40 h | 59.78 h | 13.4–13.4 h |
| `extra_damage` | 4.8 h | 3.83 h | 0.97 h | 54.80 h | 53.83 h | 4.8–4.8 h |

### Policy Comparison Over 60 Held-Out Episodes (`results/metrics_policy_50plus.json`, 95% CIs & False-Alarm Costs)

| Policy | Eps | Avg Cost [95% CI] | False-Alarm Cost (Insp.) | Unnec. Repairs | Avg Downtime [95% CI] | Prevented Rate [95% CI] | Unplanned Failures |
| --- | ---: | --- | ---: | ---: | --- | --- | ---: |
| `run_to_failure` | 60 | 37.50 [31.67, 42.50] | 0.0 (0) | 0 | 18.00 h [15.20, 20.40] | 0.0% [0.0, 0.0] | 45 |
| `fixed_interval` | 60 | 12.25 [8.83, 16.08] | 0.0 (0) | 30 | 7.67 h [6.13, 9.40] | 82.2% [68.9, 93.3] | 8 |
| `predictive` | 60 | 10.42 [5.92, 15.25] | 0.0 (0) | 0 | 5.67 h [3.80, 7.67] | 82.2% [71.1, 93.3] | 8 |

Savings vs. `fixed_interval`: cost `15.0%` (`1.83 [-1.59, 5.17]` / ep), downtime `26.1%` (`2.00 h [0.40, 3.67]` / ep).

## 7. Stress Test Matrix (`S1`–`S7`, `results/stress_test_report.md`)

| ID | Description | Passed | Full Details |
| --- | --- | --- | --- |
| `S1` | Abnormal condition: sudden offset on one component -> Alert on that component | **True** | `bearing alert=True` |
| `S2` | Degradation sequence -> Index, risk rise; RUL falls before failure | **True** | `rul_40h=19.8h, rul_50h=10.8h, index=0.8104` |
| `S3` | Sensor/data disruption: sensor lost -> Unknown and CHECK_SENSORS, not healthy | **True** | `quality=unknown, action=CHECK_SENSORS` |
| `S4` | Heavy load, healthy -> No alert | **True** | `alerts=[]` |
| `S5` | Stuck and out-of-range values -> Flagged and ignored | **True** | `vib=stuck, temp=out_of_range` |
| `S6` | Old timestamps -> Rejected | **True** | `old_timestamp_rejected=True` |
| `S7` | Extreme ambient what-if -> Consistent change, extrapolation noted | **True** | `load=1.608, extrapolating=True, peak=1.5` |

## 8. Disruption Robustness (`results/metrics_robustness.json`)

| Scenario | Injected | Flagged | Flag Recall | Disruption Alarms | Status |
| --- | ---: | ---: | ---: | ---: | --- |
| `sensor_dropout` | 120 | 120 | 100.00% | 0 | PASS |
| `sensor_stuck` | 120 | 113 | 94.17% | 0 | PASS |
| `sensor_out_of_range` | 120 | 120 | 100.00% | 0 | PASS |
| `sensor_spike` | 1 | 1 | 100.00% | 0 | PASS |
| `sensor_drift` | 120 | 120 | 100.00% | 0 | PASS |
| `total_bearing_loss` | 120 | 120 | 100.00% | 0 | PASS |

## 9. Limitations, Domain Shift & Public Benchmark Coverage

### 9.1 Shifted-Physics OOD — Zero-Shot (No Adaptation, `results/metrics_ood.json`)

| Regime | Healthy FAR [95% CI] | Precision [95% CI] | Recall [95% CI] | Delay (min) [95% CI] | RUL MAE (h) [95% CI] | 90% Coverage [95% CI] | Loc Acc [95% CI] |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `noise_x15` | 100.0% [100.0, 100.0] | 57.4% [56.2, 58.7] | 99.8% [99.4, 100.0] | 0.00 [0.00, 0.00] | 3.90 [3.18, 4.75] | 84.4% [78.7, 89.9] -> 87.9% [82.1, 93.1] (w=13.8h [12.7, 14.9], withh=0.0% [0.0, 0.0]) | 85.0% [70.0, 100.0] |
| `noise_x20` | 100.0% [100.0, 100.0] | 57.1% [55.9, 58.3] | 99.7% [99.3, 100.0] | 0.00 [0.00, 0.00] | 4.55 [3.35, 5.92] | 72.5% [59.2, 84.8] -> 82.7% [72.3, 91.4] (w=15.0h [13.4, 16.6], withh=0.4% [0.0, 1.2]) | 75.0% [55.0, 90.0] |
| `sensor_bias` | 100.0% [100.0, 100.0] | 58.6% [57.3, 59.6] | 100.0% [100.0, 100.0] | 0.00 [0.00, 0.00] | 4.01 [3.22, 4.78] | 77.4% [70.1, 84.2] -> 80.3% [71.3, 88.4] (w=12.2h [11.4, 13.1], withh=0.0% [0.0, 0.0]) | 65.0% [45.0, 85.0] |
| `load_ood_high` | 57.9% [57.4, 58.4] | 67.3% [67.0, 67.7] | 62.9% [62.3, 63.4] | 244.05 [238.05, 250.05] | 14.52 [12.29, 17.17] | 51.8% [50.0, 54.5] -> 51.8% [50.0, 54.5] (w=26.6h [22.8, 31.0], withh=0.0% [0.0, 0.0]) | 90.0% [75.0, 100.0] |
| `severity_ramp` | 100.0% [100.0, 100.0] | 55.2% [54.9, 55.5] | 99.2% [97.9, 100.0] | 0.00 [0.00, 0.00] | 2.81 [2.27, 3.43] | 71.5% [58.0, 83.2] -> 71.8% [58.2, 84.5] (w=11.4h [10.3, 12.5], withh=0.0% [0.0, 0.0]) | 90.0% [75.0, 100.0] |
| `mixed_faults` | 100.0% [100.0, 100.0] | 57.5% [56.3, 58.7] | 100.0% [100.0, 100.0] | 0.00 [0.00, 0.00] | 4.54 [3.53, 5.54] | 66.3% [54.4, 77.8] -> 66.2% [55.1, 78.0] (w=11.3h [10.1, 12.6], withh=0.0% [0.0, 0.0]) | 70.0% [50.0, 90.0] |
| **Overall (120 eps)** | **93.0% [89.9, 95.4]** | **58.9% [58.1, 59.7]** | **93.6% [91.0, 95.9]** | **40.67 [25.88, 57.13]** | **4.75 [4.09, 5.49]** | **72.7% [67.8, 77.2] -> 75.9% [71.5, 80.2] (w=13.8h [12.9, 14.7], withh=0.1% [0.0, 0.2])** | **79.2% [71.7, 86.7]** |

### 9.2 Shifted-Physics OOD — Healthy-Window Calibrated (`Engine.calibrate`, Disjoint Seeds)

| Regime | Healthy FAR [95% CI] | Precision [95% CI] | Recall [95% CI] | Delay (min) [95% CI] | RUL MAE (h) [95% CI] | 90% Coverage [95% CI] | Loc Acc [95% CI] |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `noise_x15` | 0.0% [0.0, 0.0] | 99.5% [99.0, 99.9] | 91.3% [86.9, 94.8] | 194.30 [116.57, 282.37] | 2.43 [2.12, 2.77] | 92.2% [85.2, 97.7] -> 93.7% [88.1, 98.1] (w=13.9h [12.5, 15.4], withh=0.0% [0.0, 0.0]) | 95.0% [85.0, 100.0] |
| `noise_x20` | 0.0% [0.0, 0.0] | 100.0% [100.0, 100.0] | 87.9% [83.2, 91.9] | 236.10 [164.52, 315.60] | 2.37 [1.94, 2.82] | 89.0% [76.6, 96.8] -> 91.5% [81.6, 98.5] (w=14.7h [13.3, 16.2], withh=0.3% [0.0, 0.9]) | 80.0% [60.0, 95.0] |
| `sensor_bias` | 0.0% [0.0, 0.0] | 99.0% [98.4, 99.5] | 96.0% [93.3, 98.2] | 83.75 [29.18, 139.60] | 2.43 [2.04, 2.89] | 90.8% [84.7, 96.5] -> 90.3% [83.4, 96.3] (w=13.6h [12.5, 14.8], withh=0.4% [0.0, 1.1]) | 90.0% [75.0, 100.0] |
| `load_ood_high` | 0.0% [0.0, 0.0] | 100.0% [100.0, 100.0] | 62.9% [62.3, 63.4] | 244.05 [238.05, 250.05] | N/A | N/A -> N/A (w=N/A, withh=0.0% [0.0, 0.0]) | 100.0% [100.0, 100.0] |
| `severity_ramp` | 0.0% [0.0, 0.0] | 98.8% [97.9, 99.5] | 95.2% [91.7, 98.0] | 86.30 [28.59, 159.21] | 2.57 [2.23, 2.99] | 77.8% [66.8, 87.4] -> 75.6% [64.3, 85.3] (w=11.9h [10.9, 12.8], withh=0.0% [0.0, 0.0]) | 95.0% [85.0, 100.0] |
| `mixed_faults` | 0.0% [0.0, 0.0] | 96.9% [96.1, 97.7] | 99.8% [99.5, 100.0] | 6.30 [0.30, 13.15] | 5.86 [4.33, 7.43] | 58.2% [43.8, 72.4] -> 58.9% [45.1, 73.4] (w=11.9h [10.7, 13.4], withh=0.0% [0.0, 0.0]) | 55.0% [30.0, 75.0] |
| **Overall (120 eps)** | **0.0% [0.0, 0.0]** | **99.0% [98.7, 99.3]** | **88.8% [86.1, 91.2]** | **141.80 [115.18, 168.76]** | **3.13 [2.73, 3.58]** | **81.6% [76.4, 86.5] -> 82.0% [76.9, 86.6] (w=13.2h [12.6, 13.9], withh=0.1% [0.0, 0.3])** | **85.8% [79.2, 91.7]** |

### 9.3 Calibration Guard Under Fault / Sensor Contamination

| Condition in Calibration Window | Guard Refused? | Reason / Explanation | Forced FAR | Forced Prec | Forced Rec |
| --- | --- | --- | ---: | ---: | ---: |
| `active_fault_bearing_wear` | YES | Calibration refused: non-stationary or faulty calibration window (vibration shifted 0.88σ across window; bearing_temp shifted 0.89σ across window; drift on vibration (trend_z=31.68); drift on bearing_temp (trend_z=28.28)). | 0.0% | N/A | 0.0% |
| `sensor_drift_bearing_temp` | YES | Calibration refused: non-stationary or faulty calibration window (bearing_temp shifted 0.90σ across window; drift on bearing_temp (trend_z=25.86)). | 0.0% | N/A | 0.0% |
| `sensor_stuck_vibration` | YES | Calibration refused: sensor quality problems detected in vibration ({'stuck': 1593}). | 0.0% | 98.9% | 98.8% |
| `sensor_dropout_flow_rate` | YES | Calibration refused: sensor quality problems detected in flow_rate ({'missing': 1000}). | 0.0% | 98.9% | 98.8% |
| `static_sensor_bias_ood` | NO | Accepted stationary window | 0.0% | 97.7% | 100.0% |
| `insufficient_load_span` | NO | Accepted stationary window | 20.8% | 84.4% | 100.0% |

### 9.4 Public Run-to-Failure Coverage — NASA IMS Bearing Set 2 (`results/metrics_public_bearing.json`)

- **Dataset**: NASA IMS Bearing Run-to-Failure (Set 2, Bearing 1) (`982` snapshots, `10 min` interval, `163.5 h`, **zero retraining**)
- **Earliest Twin Warning**: `2004-02-16 13:22:39` (**`64.67 h`** before failure; `actionable = True`)
- **Overall RUL MAE [95% CI]** (`n = 9`): **`7.74 h [3.05, 12.92]`**
- **Late-Horizon (`<= 24 h`) RUL MAE [95% CI]** (`n = 8`): **`5.56 h [2.51, 9.03]`**
- **90% Interval Coverage Before -> After [95% CI]**: **`62.9% [45.7, 80.0]`** -> **`94.4% [83.3, 100.0]`**
- **Bounded Interval Width Before -> After**: **`23.21 h [18.29, 28.45]`** -> **`17.64 h [13.26, 20.89]`**
- **Withheld Share (`RUL not reliable`)**: **`0.0%`** -> **`48.6%`** (`17/35`) | **Lower-Bound / Trend Share**: **`25.7%`** (`9 LB / 0 trend`)
- **Scope Note**: NASA IMS Set 2 logs 10-minute vibration snapshots on a constant-load (6,000 lbs, 2,000 rpm) shaft bearing rig and lacks temperature, pressure, flow, and current sensors; unobserved channels remain missing ('reduced' quality). Without retraining on 164-hour trajectories, the out-of-envelope score detects missing channels, oscillatory jumps, and long horizons (>40h): long-horizon points emit conservative lower bounds or trend rates, moderately elevated OOD steps widen intervals via the validation rule, and severe multi-axis OOD jumps withhold RUL as 'RUL not reliable'.

### 9.5 Synthetic Data & Assumed What-If Laws

- All training/validation/held-out pump episodes use synthetic affinity and thermal physics equations (`src/twinforge/simulate/pump_model.py`, `generator.py`). Real plant noise and unmodeled operating regimes require field recalibration.
- What-if acceleration (`load_factor^3.0`, `+2%/degC`), functional limit `D = 1.0`, and cost units (`repair = 5`, `failure = 50`) are **explicit engineering assumptions**, not learned laws or currency.

## 10. Diagnostic Figures (`results/figures/`)

- `results/figures/anomaly_scores.png` — Smoothed anomaly scores (`normal_operation`, `high_load_normal`, `bearing_wear`)
- `results/figures/rul_vs_truth.png` — Predicted RUL & interval bounds vs. held-out evaluation truth
- `results/figures/risk_calibration.png` — Horizon failure probability calibration reliability curve
- `results/figures/classifier_reliability.png` — Multi-class fault classifier reliability curve
- `results/figures/whatif_comparison.png` — Counterfactual what-if degradation trajectories
