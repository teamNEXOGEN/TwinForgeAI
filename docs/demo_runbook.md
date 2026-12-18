# Live Demo Runbook

## Pre-Demo Verification

1. Confirm `config/asset_profile.yaml` loads `centrifugal_pump_01`.
2. Start the server (`node mock/mock_server.js` or backend API) on `http://127.0.0.1:8000`.
3. Call `POST /api/reset` so no stale timestamps (`409`) remain from an earlier run.

## Demonstration Sequence

1. **Normal & High-Load Operation (A1)**:
   - Inject `normal_operation`, then `high_load_normal`.
   - Show that expected values track `load` and `ambient_temp` and **no alerts** are raised.
2. **Fault Injection & Diagnosis (A2)**:
   - Inject `bearing_wear` (or `cavitation` / `overheating` / `seal_leakage`).
   - Show rising `anomaly_score`, `ALERT` tile status, highlighted pump component, and causal explanation.
3. **What-If Simulation & Decision (A3)**:
   - Post `POST /api/whatif` with `{"component": "bearing", "load_factor": 1.3}`.
   - Compare baseline vs. modified `hours_to_limit`, review `assumptions`, inspect recommendation (`SCHEDULE_REPAIR` / `REDUCE_LOAD_AND_REPAIR_NOW`), and test `POST /api/approval`.
4. **Sensor Disruption Stress Test (S3/S5)**:
   - Inject `sensor_fault`.
   - Confirm `data_quality` becomes `"unknown"`, recommendation becomes `CHECK_SENSORS`, and dead sensors never display as healthy.
