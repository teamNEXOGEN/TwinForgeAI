# Judging & Evaluation Checklist (`PS §9` & `PS §10`)

## Official PS §9 Weights

| Area | Weight | Evidence in TwinForgeAI |
|---|---:|---|
| Digital Twin Fidelity & State Estimation | 15% | `src/twinforge/twin/`, `state/baseline.py`, `models/training_report.json` |
| Anomaly Detection & Fault Diagnosis | 20% | `src/twinforge/anomaly/`, `high_load_normal` quiet, localization per failure mode |
| Failure Prediction / RUL Quality | 20% | `src/twinforge/predict/`, early/late RUL MAE, coverage, Brier score |
| What-If Simulation & Decision Quality | 15% | `src/twinforge/whatif/`, `decide/`, sanity rules & stated assumptions |
| Robustness, Latency & Sensor-Failure Handling | 10% | `preprocess/`, `evaluate/robustness.py`, `evaluate/latency.py`, S1–S7 |
| Technical Innovation / AI Depth | 10% | Maintenance timing optimizer, uncertainty bands, causal tracing, multi-agent orchestration |
| Demonstration & Explainability | 10% | Live 5-min demo, factual reasons on every action, honest limitations |

## Required Stress Tests (`Blueprint §13.3`)

- [ ] `S1`: Sudden offset on one component → Alert on that component
- [ ] `S2`: Gradual degradation sequence → Index and risk rise, RUL falls before failure
- [ ] `S3`: Sensor lost → `unknown` quality and `CHECK_SENSORS`, never healthy
- [ ] `S4`: Heavy load, healthy → Zero alerts
- [ ] `S5`: Stuck and out-of-range values → Flagged and ignored
- [ ] `S6`: Old timestamps → Rejected (`ValueError` / `HTTP 409`)
- [ ] `S7`: Extreme ambient what-if → Consistent change with extrapolation noted
