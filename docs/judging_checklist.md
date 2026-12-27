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

- [x] `S1`: Sudden offset on one component → Alert on that component (`bearing alert=True`, verified via `scripts/run_stress_tests.py` & live `/api/evaluation/benchmark`)
- [x] `S2`: Gradual degradation sequence → Index and risk rise, RUL falls before failure (`rul_40h=19.8h`, `rul_50h=10.8h`, `index=0.8104`, verified via `scripts/run_stress_tests.py`)
- [x] `S3`: Sensor lost → `unknown` quality and `CHECK_SENSORS`, never healthy (`quality=unknown`, `action=CHECK_SENSORS`, verified via `scripts/run_stress_tests.py`)
- [x] `S4`: Heavy load, healthy → Zero alerts (`0/1000` alerts on `normal_operation` & `high_load_normal`, verified in QA + `scripts/run_stress_tests.py`)
- [x] `S5`: Stuck and out-of-range values → Flagged and ignored (`vib=stuck`, `temp=out_of_range`, verified via `scripts/run_stress_tests.py`)
- [x] `S6`: Old timestamps → Rejected (`ValueError` / `HTTP 409`, `old_timestamp_rejected=True`, verified via `scripts/run_stress_tests.py`)
- [x] `S7`: Extreme ambient what-if → Consistent change with extrapolation noted (`load=1.608`, `extrapolating=True`, `peak=1.5`, verified via `scripts/run_stress_tests.py`)

## Final QA Sign-Off (`2026-12-27`)

- **Full Verification Report:** [final_verification.md](file:///home/deba/Desktop/TwinForgeAI/results/final_verification.md) (fresh clone `/tmp/twinforge-qa-clone` + production `vite build` on `:5179` -> `:8019`)
- **Live Screenshots:** `submission/evidence/screenshots/` (`dashboard.png`, `judge_console.png`, `bearing_wear_alert.png`, `alert_view.png`, `component_graph.png`, `cavitation_alert.png`, `whatif.png`, `evidence_page.png`, `replay_view.png`)
- **Honest Known Gaps Logged in Report:**
  - `bearing_wear` live 10-seed RUL MAE (`4.50h`, cov `76.5%`) & `overheating` (`4.23h`, cov `100%`) exceed `2x` offline MAE (`1.53h`, `2.01h`); `cavitation` (`3.07h`, cov `96.5%`) & `seal_leakage` (`1.90h`, cov `98.5%`) pass.
  - Pre-suppression `sensor_drift` alarms (`4` ticks on `seed=102`, `31` ticks across 10 seeds, `30` in `run_robustness_tests.py` `5/6`).
  - `shaft_misalignment` first diagnoses at `tick 21` (`0` detections in ticks `1..20`; `0` mode flips afterward).
  - `tests/test_physical_pump.py` (`73/74`) and `tests/integration/test_full_cycle.py` (`6/7`) each have 1 failing test case; 10 `Backend/backend/tests` files require `pytest`.
