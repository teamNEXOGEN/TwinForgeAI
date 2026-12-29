# Dashboard Specification

Follows Problem Statement §4.5 and Blueprint §10.17 for the `centrifugal_pump_01` asset. Meaning is always shown in **words as well as colour** (never colour alone). Keep the last `500` points per chart and test at projector resolution.

## Layout Panels

1. **Header & Stale-Data Banner**: Displays `TwinForgeAI | centrifugal_pump_01 | link: live/disconnected | data time`; shows a clear `STALE DATA` warning banner when no sample arrives.
2. **Component Tiles**: Selectable row for `[Motor] [Coupling] [Shaft] [Bearing] [Impeller] [Volute Casing] [Wear Rings] [Mechanical Seal] [Suction Line]` showing health `0–100` and text status (`normal` / `ALERT` / `NO DATA`).
3. **2D Pump Schematic**: Highlights the affected/selected pump component and upstream/downstream dependency path.
4. **Component Health Chart**: Health `0–100` trend per component over the last `500` samples.
5. **Signal Selector & Measured vs. Expected Chart**: Selector over `vibration`, `bearing_temp`, `motor_temp`, `suction_pressure`, `discharge_pressure`, `flow_rate`, `rpm`, `motor_current`, `seal_leakage` plotting measured value against baseline expected value.
6. **Risk, RUL Trend & Failure-Mode Panel**: Displays RUL (`rul_h`, `rul_low_h`–`rul_high_h` band), `risk_in_horizon`, and pump failure-mode matches (`bearing_wear`, `cavitation`, `overheating`, `seal_leakage`).
7. **Recommendation & Human Review**: Shows `action`, factual `reasons`, pump inspection guidance, `status: pending_engineer_review`, and `[Approve] [Reject] [Modify]` controls.
8. **What-If Panel**: Controls for `load_factor` (`0.3–1.5`), `ambient_delta` (`-15..+20 °C`), `extra_damage` (`0–0.8`), `repair_at_h` (`0–48 h`), plotting baseline vs. modified `index_path` (`1.0 = functional limit`) with explicit assumptions.
9. **Recent Events & Maintenance Log**: Latest 50 events (`alert`, `scenario`, `maintenance`, `approval`).
10. **Evaluation Panel (Display-Only)**: Shows precision, recall, F1, false alarms/day, detection latency, lead time, RUL error, and predicted vs. ground truth overlay (never fed into the prediction pipeline).
