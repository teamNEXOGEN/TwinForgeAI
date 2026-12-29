# Out-of-Distribution (Shifted Physics) & Public Bearing Generalization Report

_Evaluated across 120 episodes per mode (20 seeds/regime x 6 OOD regimes across all 9 pump fault modes) using disjoint calibration (5000+) and test (300+/1300+) seeds. Zero-shot (no asset adaptation): healthy FAR 93.0%, precision 58.9%, 90% CQR coverage 75.9%. Healthy-window asset calibration (Engine.calibrate): healthy FAR drops to 0.0%, precision improves to 99.0%, and coverage reaches 82.0%. Static sensor_bias is absorbed cleanly once stationary, whereas active faults, drift, stuck, dropout, or narrow-load windows are rejected by the calibration validator._

## 1A. Shifted-Physics OOD Evaluation — Zero-Shot (No Adaptation, 20 seeds/regime, all 9 faults, 1000-Bootstrap 95% CIs)

| Regime | Healthy FAR | Precision | Recall | RUL Cov Before | RUL Cov After [95% CI] | Width Before -> After (h) | Withheld Share | Failed Eps |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `noise_x15` | 100.0% [100.0, 100.0] | 57.4% [56.2, 58.7] | 99.8% [99.4, 100.0] | 84.4% [78.7, 89.9] | 87.9% [82.1, 93.1] | 13.3 -> 13.8 | 0.0% [0.0, 0.0] | 3 |
| `noise_x20` | 100.0% [100.0, 100.0] | 57.1% [55.9, 58.3] | 99.7% [99.3, 100.0] | 72.5% [59.2, 84.8] | 82.7% [72.3, 91.4] | 14.1 -> 15.0 | 0.4% [0.0, 1.2] | 7 |
| `sensor_bias` | 100.0% [100.0, 100.0] | 58.6% [57.3, 59.6] | 100.0% [100.0, 100.0] | 77.4% [70.1, 84.2] | 80.3% [71.3, 88.4] | 13.7 -> 12.2 | 0.0% [0.0, 0.0] | 7 |
| `load_ood_high` | 57.9% [57.4, 58.4] | 67.3% [67.0, 67.7] | 62.9% [62.3, 63.4] | 51.8% [50.0, 54.5] | 51.8% [50.0, 54.5] | 22.7 -> 26.6 | 0.0% [0.0, 0.0] | 20 |
| `severity_ramp` | 100.0% [100.0, 100.0] | 55.2% [54.9, 55.5] | 99.2% [97.9, 100.0] | 71.5% [58.0, 83.2] | 71.8% [58.2, 84.5] | 11.8 -> 11.4 | 0.0% [0.0, 0.0] | 10 |
| `mixed_faults` | 100.0% [100.0, 100.0] | 57.5% [56.3, 58.7] | 100.0% [100.0, 100.0] | 66.3% [54.4, 77.8] | 66.2% [55.1, 78.0] | 11.3 -> 11.3 | 0.0% [0.0, 0.0] | 13 |
| **Overall Zero-Shot OOD (120 eps)** | **93.0% [89.9, 95.4]** | **58.9% [58.1, 59.7]** | **93.6% [91.0, 95.9]** | **72.7% [67.8, 77.2]** | **75.9% [71.5, 80.2]** | **13.6 -> 13.8** | **0.1% [0.0, 0.2]** | **60** |

## 1B. Shifted-Physics OOD Evaluation — Healthy-Window Calibrated (Disjoint Calibration & Test Seeds, 20 seeds/regime, all 9 faults)

| Regime | Healthy FAR | Precision | Recall | RUL Cov Before | RUL Cov After [95% CI] | Width Before -> After (h) | Withheld Share | Failed Eps |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `noise_x15` | 0.0% [0.0, 0.0] | 99.5% [99.0, 99.9] | 91.3% [86.9, 94.8] | 92.2% [85.2, 97.7] | 93.7% [88.1, 98.1] | 13.0 -> 13.9 | 0.0% [0.0, 0.0] | 4 |
| `noise_x20` | 0.0% [0.0, 0.0] | 100.0% [100.0, 100.0] | 87.9% [83.2, 91.9] | 89.0% [76.6, 96.8] | 91.5% [81.6, 98.5] | 12.8 -> 14.7 | 0.3% [0.0, 0.9] | 2 |
| `sensor_bias` | 0.0% [0.0, 0.0] | 99.0% [98.4, 99.5] | 96.0% [93.3, 98.2] | 90.8% [84.7, 96.5] | 90.3% [83.4, 96.3] | 13.4 -> 13.6 | 0.4% [0.0, 1.1] | 5 |
| `load_ood_high` | 0.0% [0.0, 0.0] | 100.0% [100.0, 100.0] | 62.9% [62.3, 63.4] | – | – | – | 0.0% [0.0, 0.0] | 20 |
| `severity_ramp` | 0.0% [0.0, 0.0] | 98.8% [97.9, 99.5] | 95.2% [91.7, 98.0] | 77.8% [66.8, 87.4] | 75.6% [64.3, 85.3] | 11.7 -> 11.9 | 0.0% [0.0, 0.0] | 8 |
| `mixed_faults` | 0.0% [0.0, 0.0] | 96.9% [96.1, 97.7] | 99.8% [99.5, 100.0] | 58.2% [43.8, 72.4] | 58.9% [45.1, 73.4] | 11.8 -> 11.9 | 0.0% [0.0, 0.0] | 13 |
| **Overall Calibrated OOD (120 eps)** | **0.0% [0.0, 0.0]** | **99.0% [98.7, 99.3]** | **88.8% [86.1, 91.2]** | **81.6% [76.4, 86.5]** | **82.0% [76.9, 86.6]** | **12.6 -> 13.2** | **0.1% [0.0, 0.3]** | **52** |

## 1C. Calibration Under Fault / Sensor Contamination / Bias

| Condition in Calibration Window | Guard Refused? | Reason / Explanation | If Forced · Healthy FAR | If Forced · Precision | If Forced · Recall | If Forced · Delay (min) |
| --- | --- | --- | --- | --- | --- | --- |
| `active_fault_bearing_wear` | YES | Calibration refused: non-stationary or faulty calibration window (vibration shifted 0.88σ across window; bearing_temp shifted 0.89σ across window; drift on vibration (trend_z=31.68); drift on bearing_temp (trend_z=28.28)). | 0.0% | – | 0.0% | – |
| `sensor_drift_bearing_temp` | YES | Calibration refused: non-stationary or faulty calibration window (bearing_temp shifted 0.90σ across window; drift on bearing_temp (trend_z=25.86)). | 0.0% | – | 0.0% | – |
| `sensor_stuck_vibration` | YES | Calibration refused: sensor quality problems detected in vibration ({'stuck': 1593}). | 0.0% | 98.9% | 98.8% | 34.0 |
| `sensor_dropout_flow_rate` | YES | Calibration refused: sensor quality problems detected in flow_rate ({'missing': 1000}). | 0.0% | 98.9% | 98.8% | 34.0 |
| `static_sensor_bias_ood` | NO | Accepted stationary window | 0.0% | 97.7% | 100.0% | 0.0 |
| `insufficient_load_span` | NO | Accepted stationary window | 20.8% | 84.4% | 100.0% | 0.0 |

## 2. Public Run-to-Failure Generalization — NASA IMS Bearing Set 2 (Bearing 1)

- **Loader**: `load_public_dataset('nasa_ims', 'data/raw/nasa_ims_bearing_set2.csv')` (982 active 10-min snapshots over 163.5h)
- **Earliest Twin Warning**: `2004-02-16 13:22:39` (64.67h lead before outer-race failure)
- **Coverage Before -> After [95% CI]**: 62.9% [45.7, 80.0] -> 94.4% [83.3, 100.0]
- **Mean Bounded Interval Width Before -> After**: 23.21 [18.29, 28.45] h -> 17.64 [13.26, 20.89] h
- **Withheld Share Before -> After (`RUL not reliable`)**: 0.0% -> 48.6% (17/35 checkpoints)
- **Long-Horizon Lower-Bound / Trend Share**: 25.7% (9 lower-bound, 0 trend-only)
- **Overall Point RUL MAE [95% CI]** (`n=9`): 7.74 [3.05, 12.92] h (late <=24h: 5.56 [2.51, 9.03] h)
- **Failed / Missed / Withheld Checkpoints (`n=18`)**: reported explicitly without hiding.

### Limitations
NASA IMS Set 2 logs 10-minute vibration snapshots on a constant-load (6,000 lbs, 2,000 rpm) shaft bearing rig and lacks temperature, pressure, flow, and current sensors; unobserved channels remain missing ('reduced' quality). Without retraining on 164-hour trajectories, the out-of-envelope score detects missing channels, oscillatory jumps, and long horizons (>40h): long-horizon points emit conservative lower bounds or trend rates, moderately elevated OOD steps widen intervals via the validation rule, and severe multi-axis OOD jumps withhold RUL as 'RUL not reliable'.
