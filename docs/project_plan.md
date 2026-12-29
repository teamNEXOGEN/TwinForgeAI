# Project Plan — Twelve Build Phases & 24-Hour Execution

## Twelve Preparation Phases (Blueprint §8)

1. **Requirements & Asset**: Lock `centrifugal_pump_01`, components, signals, and functional limits (`config/asset_profile.yaml`).
2. **Environment**: Python 3.12+ venv, editable package (`src/twinforge`), and Node.js 22+.
3. **Data Generation**: Reproducible pump simulator (`simulate/`) with separate `(telemetry, truth)` frames.
4. **Preprocessing**: Causal `align()`, missing/out-of-range/stuck flags, and unit normalization (`ingest/`, `preprocess/`).
5. **Digital Twin**: `TwinState`, `ComponentGraph`, `StateHistory`, and SQLite `Store` (`twin/`, `storage/`).
6. **A1 Monitoring**: Ridge baseline (`state/`) + trailing-median z-score + persistence + diagnosis (`anomaly/`).
7. **A2 Prediction**: Degradation index, Theil-Sen RUL + CI, Monte Carlo risk, calibration (`predict/`).
8. **A3 What-If & Decisions**: Copy-only hourly projection, ordered rules, optimizer, human review (`whatif/`, `decide/`).
9. **Backend API / Mock**: REST + WebSocket service (`mock/` & `backend/`).
10. **Frontend Dashboard**: Component tiles, 2D pump schematic, charts, what-if, approval, evaluation overlay.
11. **Integration & Stress Testing**: Causality, no-leakage, S1–S7 stress tests, latency benchmarks (`evaluate/`).
12. **Deployment & Demo**: Offline scripts, `docs/`, and 5-minute timed rehearsal.

## 24-Hour Event Cut-Order Rule (Blueprint §9)

If time runs short at the event, cut **optional** polish first (extra animations, multi-agent complexity); **never cut** A1, A2, A3, S1–S3 stress tests, no-leakage tests, or honest limitations.
