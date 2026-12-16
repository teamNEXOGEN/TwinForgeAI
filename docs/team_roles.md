# Five-Member Team Structure & Ownership (`Blueprint §11`)

## Member Roles

- **M1 — Technical Lead**: Architecture, `engine.py`, `twin/`, `whatif/`, backend API, mentoring M4 & M5.
- **M2 — Integration, Quality & Deployment**: Git workflow, CI, `tests/`, `scripts/replay.py`, start scripts, disruption tests, offline readiness.
- **M3 — AI/ML, Evaluation & Lead Presenter**: `state/`, `anomaly/`, `predict/`, `evaluate/`, threshold tuning on validation runs, performance evidence.
- **M4 — Data & Simulation**: `simulate/pump_model.py`, `simulate/faults.py`, `simulate/generator.py`, `ingest/`, `preprocess/`, dataset licences.
- **M5 — Dashboard & Recommendations**: `decide/recommend.py`, `decide/rules.py`, pump schematic, dashboard views, and screenshots.

## Responsibility Summary

| Code Area | Owner | Backup | Reviewer |
|---|---|---|---|
| `engine.py`, `twin/`, `whatif/` | M1 | M2 | M3 |
| `tests/`, `mock/`, `deploy/` | M2 | M1 | M1 |
| `state/`, `anomaly/`, `predict/`, `evaluate/` | M3 | M1 | M1 |
| `simulate/`, `preprocess/`, `ingest/` | M4 | M3 | M1 |
| `decide/`, UI & schematic | M5 | M2 | M2 |
| `storage/` | M1 | M4 | M2 |
