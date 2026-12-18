# TwinForgeAI Backend API Reference

Base URL: `http://localhost:8000` (the frontend reaches it through the Vite proxy / `nginx.conf`: `/api` and `/ws`).
Interactive docs while the server runs: `/docs` (Swagger) and `/redoc`. Machine-readable spec: `docs/openapi.json`
(regenerate with `python scripts/export_openapi.py`).

## Endpoints

| Method | Path | Summary |
|---|---|---|
| `GET` | `/api/admin/stats` | Storage and latency statistics |
| `GET` | `/api/approval` | Latest decision for the current episode |
| `POST` | `/api/approval` | Engineer approves, rejects or modifies the recommendation |
| `GET` | `/api/components` | Per-component health |
| `GET` | `/api/evaluation/rul-vs-truth` | Predicted RUL vs simulator ground truth (evaluation only) |
| `GET` | `/api/events` | Event log, newest first |
| `GET` | `/api/failure-modes` | Failure modes and their sensor signatures |
| `GET` | `/api/forecast` | Risk and remaining-useful-life forecast with uncertainty band |
| `GET` | `/api/graph` | Component dependency graph |
| `GET` | `/api/health` | Liveness and basic status |
| `GET` | `/api/maintenance` | List work orders |
| `POST` | `/api/maintenance` | Create a work order |
| `POST` | `/api/maintenance/from-recommendation` | Create a work order from the current recommendation |
| `PATCH` | `/api/maintenance/{order_id}` | Update a work order's status or note |
| `GET` | `/api/metrics` | Measured performance of the current run |
| `GET` | `/api/recommendation` | Recommended action with explanation |
| `GET` | `/api/replay/status` | Playback status |
| `POST` | `/api/replay/{action}` | Playback control: play, pause, speed, reset, step |
| `GET` | `/api/scenarios` | Available scenarios |
| `POST` | `/api/scenarios/inject` | Inject a scenario (starts a new episode) |
| `GET` | `/api/state` | Current digital-twin state |
| `GET` | `/api/telemetry` | Recent twin states (history) |
| `POST` | `/api/telemetry` | Ingest one external multi-sensor reading |
| `POST` | `/api/whatif` | Simulate a change in load, ambient temperature or maintenance timing |
Plus the WebSocket `/ws/state`: sends `{"type":"state","data":<TwinState>}` immediately on connect and after every tick;
the client may send the text `ping` and receives `{"type":"pong"}`.

## Error format (every error, every endpoint)

```json
{"error": "unknown scenario 'meltdown'", "code": "bad_request", "detail": null}
```
`422` = validation (field named in `error`), `400` = bad request, `404` = not found, `409` = conflict. Never a bare 500 page.

## Key behaviours

- **Honest estimation:** the estimate uses sensor measurements only. Ground truth exists only in a separate log used by
  `/api/evaluation/rul-vs-truth` and `/api/metrics` (guarded by `tests/test_no_leakage.py`).
- **What-if bounds:** `load_delta_pct` -50..60, `ambient_delta_c` -20..30, `delay_maintenance_days` 0..60. All-zero equals the baseline exactly.
- **Replay controls:** `POST /api/replay/{play,pause,speed,reset,step}`; `step` advances `speed` ticks (default 1) even when paused. Speed range 0.25-10.
- **External data:** `POST /api/telemetry` scores one reading (scenario becomes `external_feed`); a missing sensor (`null`) is treated as a dropout.
- **Scenarios (9):** normal_operation, high_load_normal, bearing_wear, cavitation, overheating, seal_leakage, sensor_stuck, sensor_dropout, sensor_drift.
- **Config:** `config/backend_settings.yaml`, overridable with `TWINFORGE_<FIELD>` environment variables (e.g. `TWINFORGE_DB_PATH`, `TWINFORGE_ENGINE`).

## Engine interface (for the AiMl team)

Set `engine: twinforge` to switch from the built-in `SimulatedEngine` to `src/twinforge/engine.py`. The adapter must implement
`EngineProtocol` in `backend/app/services/engine_service.py`: `current, step, ingest, inject, reset, scenarios, history, whatif,
recommendation, forecast, graph, failure_modes, rul_vs_truth, metrics`. Each returns the same dict shapes as the endpoints above, so
the frontend does not change. Until it exists, selecting it fails at startup with a clear message.
