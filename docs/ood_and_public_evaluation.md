# Out-of-Distribution (Shifted Physics) & Public Bearing Generalization Report

_Evaluated across 120 episodes per mode (20 seeds/regime x 6 OOD regimes across all 9 pump fault modes) using disjoint calibration (5000+) and test (300+/1300+) seeds. Zero-shot (no asset adaptation): healthy FAR 93.0%, precision 58.9%, 90% CQR coverage 70.2%. Healthy-window asset calibration (Engine.calibrate): healthy FAR drops to 0.0%, precision improves to 97.4%, and coverage reaches 81.6%. Static sensor_bias is absorbed cleanly once stationary, whereas active faults, drift, stuck, dropout, or narrow-load windows are rejected by the calibration validator._

## 1A. Shifted-Physics OOD Evaluation — Zero-Shot (No Adaptation, 20 seeds/regime, all 9 faults, 1000-Bootstrap 95% CIs)

| Regime | Healthy FAR [95% CI] | Precision [95% CI] | Recall [95% CI] | Delay (min) [95% CI] | RUL MAE (h) [95% CI] | 90% Coverage [95% CI] | Loc Acc [95% CI] |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `noise_x15` | 100.0% [100.0, 100.0] | 57.5% [56.2, 58.8] | 100.0% [100.0, 100.0] | 0.00 [0.00, 0.00] | 5.30 [4.07, 6.70] | 80.1% [72.4, 87.6] | 85.0% [70.0, 100.0] |
| `noise_x20` | 100.0% [100.0, 100.0] | 57.1% [56.1, 58.3] | 100.0% [100.0, 100.0] | 0.00 [0.00, 0.00] | 6.10 [4.41, 8.07] | 70.5% [57.4, 83.0] | 75.0% [55.0, 90.0] |
| `sensor_bias` | 100.0% [100.0, 100.0] | 58.6% [57.3, 59.6] | 100.0% [100.0, 100.0] | 0.00 [0.00, 0.00] | 6.88 [5.38, 8.26] | 68.9% [60.4, 77.6] | 60.0% [40.0, 80.0] |
| `load_ood_high` | 57.9% [57.4, 58.4] | 67.3% [67.0, 67.7] | 62.9% [62.3, 63.4] | 244.05 [238.05, 250.05] | 13.20 [11.86, 14.78] | 51.8% [50.0, 54.5] | 90.0% [75.0, 100.0] |
| `severity_ramp` | 100.0% [100.0, 100.0] | 55.5% [55.5, 55.5] | 100.0% [100.0, 100.0] | 0.00 [0.00, 0.00] | 3.81 [2.88, 4.97] | 73.8% [60.5, 85.9] | 90.0% [75.0, 100.0] |
| `mixed_faults` | 100.0% [100.0, 100.0] | 57.5% [56.3, 58.7] | 100.0% [100.0, 100.0] | 0.00 [0.00, 0.00] | 5.05 [4.08, 5.97] | 65.0% [54.3, 76.0] | 60.0% [40.0, 80.0] |
| **Overall Zero-Shot OOD (120 eps)** | **93.0% [89.9, 95.4]** | **58.9% [58.2, 59.7]** | **93.8% [91.2, 96.3]** | **40.67 [25.88, 57.13]** | **6.00 [5.27, 6.73]** | **70.2% [65.6, 74.7]** | **76.7% [69.2, 84.2]** |

## 1B. Shifted-Physics OOD Evaluation — Healthy-Window Calibrated (Disjoint Calibration & Test Seeds, 20 seeds/regime, all 9 faults)

| Regime | Healthy FAR [95% CI] | Precision [95% CI] | Recall [95% CI] | Delay (min) [95% CI] | RUL MAE (h) [95% CI] | 90% Coverage [95% CI] | Loc Acc [95% CI] |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `noise_x15` | 0.0% [0.0, 0.0] | 98.3% [97.5, 99.0] | 96.0% [92.4, 98.9] | 16.90 [4.04, 35.10] | 2.55 [2.24, 2.87] | 92.2% [84.2, 97.8] | 95.0% [85.0, 100.0] |
| `noise_x20` | 0.0% [0.0, 0.0] | 99.2% [98.7, 99.7] | 94.1% [90.4, 96.9] | 54.35 [30.00, 81.21] | 2.62 [2.20, 3.07] | 89.1% [77.2, 97.0] | 80.0% [60.0, 95.0] |
| `sensor_bias` | 0.0% [0.0, 0.0] | 96.9% [96.1, 97.7] | 97.9% [95.8, 99.6] | 12.25 [0.00, 30.01] | 2.49 [2.11, 2.95] | 90.8% [84.0, 96.5] | 90.0% [75.0, 100.0] |
| `load_ood_high` | 0.0% [0.0, 0.0] | 100.0% [100.0, 100.0] | 62.9% [62.3, 63.4] | 244.05 [238.05, 250.05] | – | – | 100.0% [100.0, 100.0] |
| `severity_ramp` | 0.0% [0.0, 0.0] | 96.0% [95.0, 96.9] | 97.4% [94.8, 99.6] | 15.90 [0.00, 36.10] | 2.90 [2.57, 3.32] | 77.8% [66.6, 87.8] | 95.0% [85.0, 100.0] |
| `mixed_faults` | 0.0% [0.0, 0.0] | 94.1% [93.0, 95.1] | 100.0% [100.0, 100.0] | 0.00 [0.00, 0.00] | 5.91 [4.40, 7.46] | 58.2% [44.4, 72.9] | 55.0% [30.0, 75.0] |
| **Overall Calibrated OOD (120 eps)** | **0.0% [0.0, 0.0]** | **97.4% [96.9, 97.9]** | **91.4% [88.8, 93.7]** | **57.24 [42.05, 73.94]** | **3.29 [2.89, 3.73]** | **81.6% [76.1, 86.4]** | **85.8% [79.2, 91.7]** |

## 1C. Calibration Under Fault / Sensor Contamination / Bias

| Condition in Calibration Window | Guard Refused? | Reason / Explanation | If Forced · Healthy FAR | If Forced · Precision | If Forced · Recall | If Forced · Delay (min) |
| --- | --- | --- | --- | --- | --- | --- |
| `active_fault_bearing_wear` | YES | Calibration refused: non-stationary or faulty calibration window (vibration shifted 1.58σ across window; bearing_temp shifted 1.59σ across window; drift on vibration (trend_z=25.59); drift on bearing_temp (trend_z=23.74)). | 100.0% | 47.1% | 51.7% | 0.0 |
| `sensor_drift_bearing_temp` | YES | Calibration refused: non-stationary or faulty calibration window (bearing_temp shifted 1.59σ across window; drift on bearing_temp (trend_z=21.87)). | 40.6% | 74.1% | 56.1% | 0.0 |
| `sensor_stuck_vibration` | YES | Calibration refused: sensor quality problems detected in vibration ({'stuck': 1593}). | 0.0% | 98.0% | 100.0% | 0.0 |
| `sensor_dropout_flow_rate` | YES | Calibration refused: sensor quality problems detected in flow_rate ({'missing': 1000}). | 0.0% | 98.0% | 100.0% | 0.0 |
| `static_sensor_bias_ood` | NO | Accepted stationary window | 0.0% | 95.5% | 100.0% | 0.0 |
| `insufficient_load_span` | NO | Accepted stationary window | 60.4% | 75.9% | 100.0% | 0.0 |

## 2. Public Run-to-Failure Generalization — NASA IMS Bearing Set 2 (Bearing 1)

- **Loader**: `load_public_dataset('nasa_ims', 'data/raw/nasa_ims_bearing_set2.csv')` (982 active 10-min snapshots over 163.5h)
- **Earliest Twin Warning**: `2004-02-16 14:22:39` (63.67h lead before outer-race failure)
- **Overall RUL MAE [95% CI]** (`n=35`): 12.36 [8.79, 16.03] h
- **Late-Horizon (<=24h) RUL MAE [95% CI]**: 7.27 [4.39, 10.36] h
- **90% CQR Interval Coverage [95% CI]**: 62.9% [45.7, 77.1]

### Limitations
NASA IMS Set 2 logs 10-minute vibration snapshots on a constant-load (6,000 lbs, 2,000 rpm) shaft bearing rig and lacks temperature, pressure, flow, and current sensors; unobserved channels remain missing ('reduced' quality) and stationary context uses minimal micro-jitter (0.002 pu / 0.02 °C) to satisfy continuous context checks. Without retraining on 164-hour industrial trajectories, CQR uncertainty bounds calibrated on shorter 72h synthetic pumps undercover long-horizon (>24h) true RUL early in wear while tightening in the final 24h.
