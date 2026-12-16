# Glossary (`Blueprint §16`)

- **Anomaly**: Behaviour differing significantly from expected operation given current load and ambient conditions.
- **Baseline**: Ridge regression model of expected normal behaviour, or the unchanged what-if projection.
- **Brier Score**: Mean squared error between predicted failure probabilities and binary outcomes (`0` is perfect).
- **Calibration**: Agreement between stated risk probabilities and observed empirical event frequencies.
- **Causal Processing**: Computation at time $t$ using only samples with timestamp $\le t$ (no centered windows or `bfill`).
- **Cavitation**: Vapor bubble formation/collapse at the pump impeller due to insufficient suction pressure (NPSH).
- **Data Leakage**: Information unavailable at prediction time influencing a model, threshold, or score.
- **Degradation Index ($D$)**: Normalized deviation ratio where $0$ = expected behaviour and $1$ = functional failure limit reached.
- **Digital Twin**: Dynamic software representation (`TwinState`) kept synchronized with incoming telemetry and supporting what-if queries.
- **Functional Failure**: Reaching a stated acceptable deviation limit (`limit_delta`), not physical destruction.
- **Ground Truth**: Known true `damage`, `fault`, and `failed` series stored under `data/truth/` for evaluation only.
- **Health Index**: Component health score $100 \times \max(0, 1 - D)$.
- **Lead Time**: Time between first valid warning and failure (must exceed `maintenance.lead_time_h` to be actionable).
- **Residual**: Measured signal value minus expected value for current operating conditions.
- **RUL**: Remaining Useful Life — estimated hours until degradation index reaches $1.0$.
- **Theil-Sen**: Non-parametric robust linear trend estimator using the median of pairwise slopes.
