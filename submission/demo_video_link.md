# Backup Demo Video Link — TwinForgeAI (`GITACVPS002`)

- **Event**: CHAKRAVYUH 2.0 · Problem Statement `GITACVPS002`
- **Backup Replay & Live Evidence**: Deterministic offline fallback via `make replay` / `/replay` (`historical_failure_replay`) + verified screenshots in [evidence/screenshots/](evidence/screenshots/) and generated reports ([performance_evidence.pdf](performance_evidence.pdf), [technical_explanation.pdf](technical_explanation.pdf)). Attach final external recording URL only after stage capture.

## Reference Demonstration Assets in Repository

- **Live 5-Minute Script**: [docs/demo_script.md](../docs/demo_script.md)
- **Recorder Checklist**: [docs/demo/demo_video_link.md](../docs/demo/demo_video_link.md)
- **Visual Walkthrough Screenshots (7 Views)**:
  - [dashboard.png](evidence/screenshots/dashboard.png)
  - [whatif.png](evidence/screenshots/whatif.png)
  - [alert_view.png](evidence/screenshots/alert_view.png)
  - [replay_view.png](evidence/screenshots/replay_view.png)
  - [component_graph.png](evidence/screenshots/component_graph.png)
  - [bearing_wear_alert.png](evidence/screenshots/bearing_wear_alert.png)
  - [cavitation_alert.png](evidence/screenshots/cavitation_alert.png)

## 5-Minute Walkthrough Sequence

1. **System Overview & Healthy Baseline**: Show normal operation, expected Ridge predictions vs live pump telemetry, and zero alerts under elevated load (`high_load_normal`).
2. **Fault Detection & Localization (A1/A2)**: Replay `bearing_wear` and `cavitation`, demonstrating load-conditioned baseline persistence gating, primary vs. secondary causal component localization, and `RULForecaster` (Kalman + CQR quantile intervals with out-of-envelope reliability bounds).
3. **What-If Decision Support (A3)**: Compare baseline vs increased load (`+30%`), ambient temperature rise (`+8 degC`), and reduced load mitigation without mutating `TwinState`.
4. **Sensor Fault Safety & Benchmarks**: Show `CHECK_SENSORS` + `unknown` degradation status under dead/stuck sensors alongside [performance_evidence.pdf](performance_evidence.pdf) (`docs/performance_evidence.md`) and `S1`–`S7` stress-test results.
