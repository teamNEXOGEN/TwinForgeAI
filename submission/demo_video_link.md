# Backup Demo Video Link — TwinForgeAI (`GITACVPS002`)

- **Event**: CHAKRAVYUH 2.0 · Problem Statement `GITACVPS002`
- **Backup Recording Status**: Pending final live UI screen capture
- **Backup Video Link**: `TBD — attach unlisted Google Drive / YouTube MP4 link after final full-system UI recording`

## Reference Demonstration Assets in Repository

- **Live 5-Minute Script**: [docs/demo_script.md](file:///home/deba/Desktop/TwinForgeAI/docs/demo_script.md)
- **Recorder Checklist**: [docs/demo/demo_video_link.md](file:///home/deba/Desktop/TwinForgeAI/docs/demo/demo_video_link.md)
- **Visual Walkthrough Screenshots (7 Views)**:
  - [dashboard.png](file:///home/deba/Desktop/TwinForgeAI/submission/evidence/screenshots/dashboard.png)
  - [whatif.png](file:///home/deba/Desktop/TwinForgeAI/submission/evidence/screenshots/whatif.png)
  - [alert_view.png](file:///home/deba/Desktop/TwinForgeAI/submission/evidence/screenshots/alert_view.png)
  - [replay_view.png](file:///home/deba/Desktop/TwinForgeAI/submission/evidence/screenshots/replay_view.png)
  - [component_graph.png](file:///home/deba/Desktop/TwinForgeAI/submission/evidence/screenshots/component_graph.png)
  - [bearing_wear_alert.png](file:///home/deba/Desktop/TwinForgeAI/submission/evidence/screenshots/bearing_wear_alert.png)
  - [cavitation_alert.png](file:///home/deba/Desktop/TwinForgeAI/submission/evidence/screenshots/cavitation_alert.png)

## 5-Minute Walkthrough Sequence

1. **System Overview & Healthy Baseline**: Show normal operation, expected Ridge predictions vs live pump telemetry, and zero alerts under elevated load (`high_load_normal`).
2. **Fault Detection & Localization (A1/A2)**: Replay `bearing_wear` and `cavitation`, demonstrating persistent z-score thresholding, causal component localization, and Theil-Sen RUL projection.
3. **What-If Decision Support (A3)**: Compare baseline vs increased load (`+30%`), ambient temperature rise (`+8 degC`), and reduced load mitigation without mutating `TwinState`.
4. **Sensor Fault Safety & Benchmarks**: Show `CHECK_SENSORS` + `unknown` degradation status under dead/stuck sensors alongside `results/performance_summary.md` and `S1`–`S7` stress-test results.
