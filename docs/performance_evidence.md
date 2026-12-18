# Performance Evidence (`PS §10 Item 5`)

All metrics below are directly measured from TwinForgeAI code runs (`models/training_report.json` and executed `notebooks/` checks). Synthetic runs carry ±15% per-run effect variation; no held-out test runs or ground truth are used during training or tuning.

## 1. State Estimation Validation (`seed = 101`, `2,880` samples)

Trained on healthy pump runs (`seeds = [1, 2, 3]`, `17,280` samples, `load_range = [0.2647, 1.3533]` pu):

| Signal | Unit | Val MAE | Val RMSE | Val $R^2$ | Residual $\sigma$ |
|---|---|---:|---:|---:|---:|
| `vibration` | `mm/s` | `0.0644` | `0.0808` | `0.9277` | `0.0808` |
| `bearing_temp` | `degC` | `0.3564` | `0.4458` | `0.9990` | `0.4458` |
| `motor_temp` | `degC` | `0.5994` | `0.7584` | `0.9980` | `0.7583` |
| `suction_pressure` | `bar` | `0.0242` | `0.0301` | `0.5256` | `0.0301` |
| `discharge_pressure` | `bar` | `0.0621` | `0.0775` | `0.9336` | `0.0775` |
| `flow_rate` | `m3/h` | `0.6714` | `0.8362` | `0.9994` | `0.8364` |
| `rpm` | `rev/min` | `3.1810` | `4.0086` | `0.9889` | `4.0093` |
| `motor_current` | `A` | `0.2094` | `0.2639` | `0.9974` | `0.2639` |
| `seal_leakage` | `mL/min` | `0.0400` | `0.0499` | `0.4783` | `0.0499` |

## 2. A1 Monitoring & Disruption Robustness (`03_error_analysis.ipynb`)

- `normal_operation`: `0.0` false alarms/day
- `high_load_normal`: `0.0` false alarms/day (heavy load alone raises no alert)
- `extreme_weather`: `0.0` false alarms/day
- `sensor_dropout`: `crashed = False`, quality flagged `missing`
- `sensor_stuck`: `crashed = False`, quality flagged `stuck`

## 3. A2 Degradation & RUL (`04_rul_evaluation.ipynb`, seeds `201, 202, 203`)

- `bearing_wear` warning lead times: `35.77 h` (`linear`), `29.77 h` (`power`), `22.73 h` (`load_driven`) — all actionable relative to `12 h` maintenance lead time
- RUL MAE (`30` forecast points): `5.98 h` overall (`6.83 h` early vs. `5.48 h` late), `RMSE = 7.66 h`
- Risk calibration: `Brier = 0.076`, `ECE = 0.0857`

## 4. A3 What-If & Pump Fault Localization (`05_pump_failure_modes.ipynb`)

- Localization matched `bearing_wear → bearing`, `cavitation → impeller`, `overheating → motor`, `seal_leakage → mechanical_seal`
- Mid-degradation `bearing` (`index = 0.5193`): baseline `hours_to_limit = 21 h`, `load_x1.3 = 10 h`, `ambient_+12C = 17 h`, `repair_at_12h = None` (`peak_index = 0.7731`)
