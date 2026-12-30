# Evidence Collection Guide (`docs/evidence/`)

This directory tracks final verification artifacts to copy into `submission/evidence/` before final submission (`PS §10 Items 5–6`):

1. **Metrics & Reports** (`results/`):
   - `metrics_a1_monitoring.json`
   - `metrics_a2_prediction.json`
   - `metrics_a3_whatif.json`
   - `metrics_robustness.json`
   - `latency_benchmark.json`
   - `fault_localization_accuracy.json`
   - `performance_summary.md`
   - `stress_test_report.md`
2. **Logs** (`logs/aiml/`, `logs/backend/`, `logs/frontend/`):
   - Test reports (`pytest_report.txt`, `pytest_junit.xml`, `coverage.xml`)
   - Scenario replay, latency, robustness, and stress-test logs
3. **Screenshots**:
   - Dashboard views at projector resolution showing normal replay, pump fault alert (`bearing_wear` / `cavitation`), what-if comparison, recommendation approval, and sensor-fault `NO DATA` state.
