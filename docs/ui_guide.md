# Dashboard Operator & Judge UI Guide

## Reading Component Status

- **`normal` (green)**: Component data quality is `ok`/`reduced` and smoothed z-score is within `z_alert`.
- **`ALERT` (red)**: Smoothed residual z-score exceeded `z_alert` for `persist` consecutive samples; inspect the causal diagnosis and failure-mode panel.
- **`NO DATA` (grey)**: Signal or context is `missing`, `stuck`, or `out_of_range`; previous health is retained and never marked healthy (`CHECK_SENSORS` recommended).

## Interactive Controls

- **Component Tile Click**: Filters forecast, recommendation, and what-if simulation to that pump component.
- **Signal Dropdown**: Switches the `Measured vs. Expected` chart between pump telemetry channels.
- **What-If Sliders + Run**: Evaluates load, ambient, damage, and repair-hour scenarios on a read-only copy of the twin without altering live state.
- **Approve / Reject / Modify**: Records engineer review on the active maintenance recommendation.
- **Judge Scenario Controls**: Inject `normal_operation`, `high_load_normal`, `bearing_wear`, `cavitation`, `overheating`, `seal_leakage`, or `sensor_fault`, or `Reset` the twin.
