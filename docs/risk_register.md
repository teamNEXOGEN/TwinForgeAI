# Risk Register

| ID | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R1 | Ground truth or future data leaks into pipeline features | Medium | Critical | `ingest/schema.py` blocks `data/truth/` paths and strips truth columns; backward-only `merge_asof` and trailing rolling windows; causality test in CI. |
| R2 | High load triggers false alarms on healthy pump | High | High | Train `Baseline` Ridge on full load/ambient range (`[0.26, 1.35]` pu); validate on `high_load_normal` and `extreme_weather`. |
| R3 | Shared `vibration` signal causes misdiagnosis (`coupling` vs `bearing`) | High | Medium | Signature-aware `diagnose()` + `diagnose_fault()` matches multi-signal directional patterns before dependency fallback. |
| R4 | Venue Wi-Fi fails during judging | High | High | Zero external API dependencies; local `mock/mock_server.js` and local Python environment run offline. |
| R5 | Simulator and model share identical constants | Medium | Medium | `simulate/faults.py` randomizes true effect sizes by ±15% and degradation exponent per run. |
| R6 | Live replay takes too long to reach fault onset | Medium | Medium | Pre-load early healthy hours and stream the transition window at fast replay speed. |
