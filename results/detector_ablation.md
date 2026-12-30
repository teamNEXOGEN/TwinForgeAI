# Anomaly Detector Ablation (Legacy L2 vs Ledoit-Wolf Mahalanobis + EWMA/CUSUM)

- **ARL Calibration Chosen**: `target_false_alarm_rate=0.0003`, `ewma_alpha=0.2`, `persist=4`, `empirical_arl0=77760.0`, `false_alarms=0`
- **Non-fault False-Alarm Rate**: Old = `0.0` vs New = `0.0`

| Fault | Component | Slow Fault | Old Delay (min) | New Delay (min) | Saved (min) | Reduction (%) | Old F1 | New F1 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| bearing_wear | bearing | No | 449 | 299 | 150 | 33.41% | 0.9957 | 0.9774 |
| cavitation | impeller | No | 374 | 224 | 150 | 40.11% | 0.9942 | 0.9679 |
| overheating | motor | No | 314 | 164 | 150 | 47.77% | 0.9799 | 0.9889 |
| seal_leakage | mechanical_seal | No | 569 | 434 | 135 | 23.73% | 0.9680 | 0.9817 |
| suction_blockage | suction_line | No | 179 | 74 | 105 | 58.66% | 0.9987 | 0.9850 |
| shaft_misalignment | shaft | No | 299 | 179 | 120 | 40.13% | 0.9620 | 0.9647 |
| coupling_looseness | coupling | Yes | 494 | 344 | 150 | 30.36% | 0.9329 | 0.9333 |
| volute_erosion | volute_casing | Yes | 404 | 194 | 210 | 51.98% | 0.9632 | 0.9873 |
| wear_ring_clearance | wear_rings | Yes | 419 | 209 | 210 | 50.12% | 0.9699 | 0.9851 |

## Non-Fault & Sensor Scenarios False-Alarm Check

| Scenario | Old FAR | New FAR |
| --- | ---: | ---: |
| normal_operation | 0.000000 | 0.000000 |
| high_load_normal | 0.000000 | 0.000000 |
| sensor_stuck | 0.000000 | 0.000000 |
| sensor_dropout | 0.000000 | 0.000000 |
| sensor_drift | 0.000000 | 0.000000 |
