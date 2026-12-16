# Judge Fault Injection Guide

Judges can trigger controlled scenarios against `http://127.0.0.1:8000` (or the dashboard judge controls) in any order:

## 1. Reset to Healthy Baseline
```bash
curl -X POST http://127.0.0.1:8000/api/reset
```

## 2. Normal & Heavy-Load Healthy (A1)
```bash
curl -X POST http://127.0.0.1:8000/api/scenarios/inject -H "Content-Type: application/json" -d '{"scenario":"high_load_normal"}'
```
Expected: `load` rises to `~1.25 pu`, expected values track the load, **zero alerts**.

## 3. Pump Failure Modes (A2)
Inject any of `"bearing_wear"`, `"cavitation"`, `"overheating"`, or `"seal_leakage"`:
```bash
curl -X POST http://127.0.0.1:8000/api/scenarios/inject -H "Content-Type: application/json" -d '{"scenario":"cavitation"}'
```
Expected: `impeller` alerts (`cavitation`), RUL/risk updates, recommendation includes pump inspection steps.

## 4. What-If Simulation & Approval (A3)
```bash
curl -X POST http://127.0.0.1:8000/api/whatif -H "Content-Type: application/json" -d '{"component":"impeller","load_factor":1.3,"ambient_delta":10}'
```

## 5. Sensor Disruption Stress Test (S3/S5)
```bash
curl -X POST http://127.0.0.1:8000/api/scenarios/inject -H "Content-Type: application/json" -d '{"scenario":"sensor_fault"}'
```
Expected: `data_quality` becomes `"unknown"`, recommendation becomes `CHECK_SENSORS`.
