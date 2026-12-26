# Out-of-Distribution (Shifted Physics) & Public Bearing Generalization Report

## 1. Shifted-Physics OOD Evaluation (Zero Retraining, 1000-Bootstrap 95% CIs)

_Evaluated zero-shot with no retraining or asset adaptation (adapt_to_asset omitted). Shifted pump curve parameters (rated RPM/flow/head) combined with sensor_bias, noise scaling, and load > 1.45 pu trigger persistent baseline mismatch false alarms (overall precision 58.6%), while load_ood_high drops recall to 62.9% and mixed/ramped degradation reduces 90% CQR coverage to 46.4%–74.0%._

| Regime | Healthy FAR [95% CI] | Precision [95% CI] | Recall [95% CI] | Delay (min) [95% CI] | RUL MAE (h) [95% CI] | 90% Coverage [95% CI] | Loc Acc [95% CI] |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `noise_x15` | 100.0% [100.0, 100.0] | 58.2% [55.7, 60.6] | 100.0% [100.0, 100.0] | 0.00 [0.00, 0.00] | 5.95 [2.85, 8.80] | 70.0% [48.9, 92.3] | 80.0% [40.0, 100.0] |
| `noise_x20` | 100.0% [100.0, 100.0] | 55.5% [53.8, 58.0] | 100.0% [100.0, 100.0] | 0.00 [0.00, 0.00] | 7.20 [3.66, 10.73] | 68.4% [48.4, 89.8] | 100.0% [100.0, 100.0] |
| `sensor_bias` | 100.0% [100.0, 100.0] | 59.3% [56.0, 61.5] | 100.0% [100.0, 100.0] | 0.00 [0.00, 0.00] | 7.26 [4.03, 10.53] | 64.9% [46.1, 84.9] | 80.0% [40.0, 100.0] |
| `load_ood_high` | 58.3% [57.5, 59.2] | 67.2% [66.9, 67.6] | 62.9% [62.1, 63.5] | 238.00 [232.00, 250.00] | 13.26 [12.47, 14.06] | 46.4% [42.9, 50.0] | 100.0% [100.0, 100.0] |
| `severity_ramp` | 100.0% [100.0, 100.0] | 55.5% [55.5, 55.5] | 100.0% [100.0, 100.0] | 0.00 [0.00, 0.00] | 4.53 [2.97, 5.94] | 74.0% [53.3, 92.3] | 100.0% [100.0, 100.0] |
| `mixed_faults` | 100.0% [100.0, 100.0] | 55.7% [54.3, 57.5] | 100.0% [100.0, 100.0] | 0.00 [0.00, 0.00] | 4.68 [3.33, 6.07] | 54.7% [26.6, 77.1] | 100.0% [100.0, 100.0] |
| **Overall OOD (30 eps)** | **93.1% [87.4, 97.3]** | **58.6% [57.1, 60.2]** | **93.8% [88.8, 98.8]** | **39.67 [8.71, 70.60]** | **6.47 [5.17, 8.00]** | **64.9% [55.8, 74.0]** | **93.3% [83.3, 100.0]** |

## 2. Public Run-to-Failure Generalization — NASA IMS Bearing Set 2 (Bearing 1)

- **Loader**: `load_public_dataset('nasa_ims', 'data/raw/nasa_ims_bearing_set2.csv')` (982 active 10-min snapshots over 163.5h)
- **Earliest Twin Warning**: `2004-02-16 14:22:39` (63.67h lead before outer-race failure)
- **Overall RUL MAE [95% CI]** (`n=35`): 14.04 [10.29, 17.68] h
- **Late-Horizon (<=24h) RUL MAE [95% CI]**: 5.68 [3.46, 8.10] h
- **90% CQR Interval Coverage [95% CI]**: 34.3% [20.0, 51.4]

### Limitations
NASA IMS Set 2 logs 10-minute vibration snapshots on a constant-load (6,000 lbs, 2,000 rpm) shaft bearing rig and lacks temperature, pressure, flow, and current sensors; unobserved channels remain missing ('reduced' quality) and stationary context uses minimal micro-jitter (0.002 pu / 0.02 °C) to satisfy continuous context checks. Without retraining on 164-hour industrial trajectories, CQR uncertainty bounds calibrated on shorter 72h synthetic pumps undercover long-horizon (>24h) true RUL early in wear (34.3% coverage overall, 14.04h MAE) while tightening to 5.68h MAE in the final 24h.
