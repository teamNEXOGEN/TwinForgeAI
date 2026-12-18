# Research Meeting Notes 02 — Anomaly Persistence, Failure Signatures & Causal Filtering

- **Focus**: Reducing transient false alarms while isolating physical pump failure modes vs sensor faults

## Decisions Recorded
1. **Persistence & Smoothing**: Adopted trailing-median smoothed residual z-scores with `z_alert = 4.0` and `persist = 10` consecutive samples, tuned only on `validation_seed101.csv` (`2,880` samples) before touching held-out seeds `201`–`205`.
2. **Directional Failure Signatures**: Mapped signed signal patterns in `anomaly/failure_rules.py` to distinguish `bearing_wear` (`vibration +, bearing_temp +`), `cavitation` (`suction_pressure -, vibration +, flow_rate -`), `overheating` (`motor_temp +, motor_current +`), `seal_leakage`, `suction_blockage`, `shaft_misalignment`, and `wear_ring_clearance`.
3. **Sensor Safety**: Added `sensor_fault.py` to detect missing, stuck, spiking, and single-channel drift faults separately from asset failures, routing total sensor loss to `unknown` health + `CHECK_SENSORS`.
