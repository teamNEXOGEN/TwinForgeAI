# TwinForgeAI API Reference

Base URL: `http://127.0.0.1:8000` (local FastAPI backend or `node mock/mock_server.js`).

## Endpoints

| Method | Path | Request Body | Response | Status Codes |
|---|---|---|---|---|
| `GET` | `/health` | None | Service health and `asset_id` | `200` |
| `GET` | `/api/state` | None | Latest `TwinState` snapshot | `200` |
| `GET` | `/api/components` | None | Pump components, states, and `feeds` graph | `200` |
| `POST` | `/api/telemetry` | `list[Sample]` (`timestamp` + pump signals) | Updated `TwinState` snapshot | `200`, `409` (non-newer timestamp), `422` (empty/invalid body) |
| `GET` | `/api/components/{component}/forecast` | None | `status`, `rul_h`, `rul_low_h`, `rul_high_h`, `risk_in_horizon`, `rate_per_h` | `200`, `404` |
| `GET` | `/api/components/{component}/recommendation` | None | `component`, `action`, `reasons`, `status`, optional `pump_guidance` | `200`, `404` |
| `POST` | `/api/whatif` | `{component, load_factor, ambient_delta, extra_damage, repair_at_h}` | `{baseline, modified}` projections with `assumptions` | `200`, `404`, `422` |
| `POST` | `/api/maintenance` | `{ts, component, work}` | Stored maintenance record | `200`, `422` |
| `GET` | `/api/events` | None | Latest 50 events (alerts, scenarios, maintenance, approvals) | `200` |
| `POST` | `/api/approval` | `{component, decision, reviewer, new_action?, notes?}` | Updated recommendation with review metadata | `200`, `404`, `422` |
| `POST` | `/api/scenarios/inject` | `{scenario}` | Updated `TwinState` snapshot | `200`, `404` |
| `POST` | `/api/replay/start` | None | `{running: true, speed_ms}` | `200` |
| `POST` | `/api/replay/stop` | None | `{running: false}` | `200` |
| `POST` | `/api/replay/speed` | `{speed_ms}` | `{speed_ms}` | `200` |
| `GET` | `/api/metrics` | None | Evaluation metrics (display-only) | `200` |
| `GET` | `/api/evaluation` | None | Predicted vs. ground-truth comparison (display-only) | `200` |
| `POST` | `/api/reset` | None | `{ok: true}` | `200` |
| `WS` | `/ws/state` | Connect | Pushes `TwinState` JSON snapshot on connect and every change | `101` |

## What-If Lever Bounds

- `load_factor`: `0.3` to `1.5`
- `ambient_delta`: `-15` to `+20` °C
- `extra_damage`: `0.0` to `0.8`
- `repair_at_h`: `0` to `48` hours (or `null`)

## Ground-Truth Isolation Rule (PS §4.5)

`/api/evaluation` and `/api/metrics` are **read-only display endpoints** for post-prediction comparison. Ground truth (`data/truth/`) is never accepted by `/api/telemetry` or fed into `Engine`.

## Honest Null RUL & Reason Semantics

Whenever the pump is healthy or no monotonic positive degradation trend is established, the AI/ML forecaster, backend state (`/api/state`), forecast (`/api/forecast`), and what-if (`/api/whatif`) endpoints never fabricate a default nominal-life RUL (such as `1200 h * health`):

- `rul_hours` (`p10`, `p50`, `p90`) and `rul_p25_h` are returned as `null` whenever no trend exists.
- `rul_reason` (or `reason` in AI/ML `forecast()`) explains why:
  - `"healthy"`: current degradation index is below the onset threshold (`min_index = 0.15`), or post-repair state resets index to healthy.
  - `"no_trend"`: index is elevated or insufficient samples/slope are available to fit a reliable positive trend (`len < 60` or `slope <= 0`).
  - `"degrading"`: active monotonic degradation trend detected; finite conformalized quantile bounds (`p10 <= p25 <= p50 <= p90`) are populated.
  - `"tripped"`: protection trip / shutdown occurred (`p10 = p50 = p90 = 0.0`).
- `prior_rul` is an optional field (`null` unless empirically derived from training/fleet degradation data).
- The maintenance optimizer (`optimize_maintenance_timing`) and recommender safely propagate `null` RUL without synthesizing schedules for healthy components.
