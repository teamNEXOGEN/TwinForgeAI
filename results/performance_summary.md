# TwinForgeAI Evaluation Summary

## A1 — Detection and Diagnosis

| Scenario | Precision | Recall | F1 | False alarms/day | Delay (min) |
|---|---:|---:|---:|---:|---:|
| healthy | N/A | N/A | N/A | 0.0000 | N/A |
| bearing_wear | 1.0000 | 0.9854 | 0.9926 | 0.0000 | 6.0 |
| cavitation | 1.0000 | 0.9884 | 0.9942 | 0.0000 | 29.0 |
| overheating | 1.0000 | 0.9551 | 0.9770 | 0.0000 | 90.0 |
| seal_leakage | 1.0000 | 0.9636 | 0.9815 | 0.0000 | 10.0 |
| suction_blockage | 1.0000 | 0.9919 | 0.9959 | 0.0000 | 22.0 |
| shaft_misalignment | 1.0000 | 0.9496 | 0.9741 | 0.0000 | 43.0 |
| coupling_looseness | 1.0000 | 0.8323 | 0.9085 | 0.0000 | 210.0 |
| volute_erosion | 1.0000 | 0.9403 | 0.9693 | 0.0000 | 157.0 |
| wear_ring_clearance | 1.0000 | 0.9298 | 0.9636 | 0.0000 | 179.0 |

## A2 — Failure Prediction & RUL

| Scenario | Lead time (h) | RUL MAE early | RUL MAE late | Coverage | Missed rate | Brier |
|---|---:|---:|---:|---:|---:|---:|
| bearing_wear | 29.77 | 2.19 | 1.88 | 0.9000 | 0.0000 | 0.0951 |
| cavitation | 29.77 | 1.58 | 2.58 | 0.8000 | 0.0000 | 0.0250 |
| overheating | 32.77 | 0.87 | 1.08 | 0.9091 | 0.0000 | 0.0123 |
| seal_leakage | 26.77 | 1.09 | 1.76 | 1.0000 | 0.0000 | 0.0156 |
| suction_blockage | 35.77 | 4.58 | 3.44 | 0.2500 | 0.0000 | 0.1534 |
| shaft_misalignment | 32.77 | 2.83 | 0.63 | 1.0000 | 0.0000 | 0.0128 |
| coupling_looseness | 29.77 | 3.65 | 1.78 | 0.9000 | 0.0000 | 0.1450 |
| volute_erosion | 32.77 | 3.12 | 0.63 | 0.9091 | 0.0000 | 0.0521 |
| wear_ring_clearance | 29.77 | 1.43 | 3.58 | 0.7000 | 0.0000 | 0.0149 |

## Latency Benchmarks

| Measure | Median (ms) | 95th percentile (ms) | Worst (ms) | Target (ms) | Pass |
|---|---:|---:|---:|---:|---|
| sync_latency | 79.91 | 96.15 | 139.42 | 1000.0 | True |
| whatif_response | 21.24 | 25.12 | 45.91 | 2000.0 | True |

## Evaluation Scope & Limitations

- Runs: 10
- Seeds: [201, 202, 203, 204, 205, 206, 207, 208, 209, 210]
- Tuned on: validation (seeds 101..128)
- Limitation: Evaluated on synthetic centrifugal pump telemetry with randomized +/-15% run parameters across all 9 pump fault modes.
- Limitation: What-if load^3 and +2%/degC laws are chosen engineering assumptions.
