# Judge Fault Injection Guide

Judges can trigger controlled scenarios against `http://127.0.0.1:8000` (or via the top-bar Scenario Injector on the dashboard) in any order:

## 1. Reset to Healthy Baseline
```bash
curl -X POST http://127.0.0.1:8000/api/replay/reset -H "Content-Type: application/json" -d '{}'
```

## 2. Normal & Heavy-Load Healthy (A1)
```bash
curl -X POST http://127.0.0.1:8000/api/scenarios/inject -H "Content-Type: application/json" -d '{"scenario":"high_load_normal"}'
```
Expected: `load_pct` rises to `~92%`, expected values track the load, **zero mechanical alerts**.

## 3. Pump Failure Modes (A2)
Inject any core fault (`"bearing_wear"`, `"cavitation"`, `"overheating"`, `"seal_leakage"`) or extended AI/ML fault (`"suction_blockage"`, `"shaft_misalignment"`, `"coupling_looseness"`, `"volute_erosion"`, `"wear_ring_clearance"`):
```bash
curl -X POST http://127.0.0.1:8000/api/scenarios/inject -H "Content-Type: application/json" -d '{"scenario":"cavitation"}'
```
Expected: `impeller` alerts (`cavitation`), RUL with P10/P25/P50/P90 uncertainty and calibrated risk update, and recommendation includes pump inspection steps.

## 4. What-If Simulation & Human-in-the-Loop Approval (A3)
```bash
curl -X POST http://127.0.0.1:8000/api/whatif -H "Content-Type: application/json" \
  -d '{"load_delta_pct":30,"ambient_delta_c":10,"delay_maintenance_days":5,"component":"impeller","extra_damage_pct":20,"repair_at_h":24}'
```
Submit engineer approval / modification / rejection:
```bash
curl -X POST http://127.0.0.1:8000/api/approval -H "Content-Type: application/json" \
  -d '{"decision":"approve","note":"Confirmed impeller inspection"}'
```

## 5. Sensor Disruption Stress Test (S3/S5)
Inject `"sensor_stuck"`, `"sensor_dropout"`, or `"sensor_drift"`:
```bash
curl -X POST http://127.0.0.1:8000/api/scenarios/inject -H "Content-Type: application/json" -d '{"scenario":"sensor_stuck"}'
```
Expected: `quality` flags the faulty sensor channel, **no false pump failure trip** occurs, and recommendation asks to inspect/recalibrate the faulty sensor.

## 6. Live Multi-Agent Orchestrator & Evaluation Evidence
```bash
curl http://127.0.0.1:8000/api/agents
curl http://127.0.0.1:8000/api/evaluation/benchmarks
curl http://127.0.0.1:8000/api/evaluation/historical-replay
```
