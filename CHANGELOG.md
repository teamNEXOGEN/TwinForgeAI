# Changelog

All notable changes to **TwinForgeAI** (`GITACVPS002`) are documented here.

## [0.1.0] - 2026-12-16
### Added
- Centrifugal water pump physics simulator (`simulate/pump_model.py`, `faults.py`, `generator.py`, `scenarios.py`) covering 9 components and 11 signals.
- Causal preprocessing, Ridge expected-state estimator, persistent z-score anomaly detector, failure signature diagnosis, and isolated sensor-fault detection.
- Prognostics stack (`predict/`): degradation index tracking, Theil-Sen RUL projection with 90% slope intervals, calibrated Monte Carlo failure risk, and uncertainty intervals.
- Digital Twin state, dependency graph (`ComponentGraph`), historical replay audit (`replay_history.py`), SQLite persistence, and multi-agent orchestrator (`agents/`).
- Copy-only What-If counterfactual simulator (`whatif/`) using stated acceleration law and ordered, human-reviewed maintenance rules (`decide/`).
- Verification suite (`43` unit + `7` integration tests), `S1`–`S7` stress tests, robustness evaluations, latency benchmarks, notebooks (`01`–`05`), docs, and submission package.
