# TwinForgeAI Evaluation Summary

## A1 — Detection and Diagnosis

| Scenario | Precision | Recall | F1 | False alarms/day | Delay (min) |
|---|---:|---:|---:|---:|---:|
| healthy | N/A | N/A | N/A | 0.0000 | N/A |
| bearing_wear | 1.0000 | 0.9976 | 0.9988 | 0.0000 | 6.0 |
| cavitation | 0.9996 | 1.0000 | 0.9998 | 0.7930 | 0.0 |
| overheating | 1.0000 | 0.9607 | 0.9799 | 0.0000 | 90.0 |
| seal_leakage | 0.9868 | 0.9636 | 0.9751 | 0.7254 | 10.0 |
| suction_blockage | 1.0000 | 0.9974 | 0.9987 | 0.0000 | 7.0 |
| shaft_misalignment | 1.0000 | 0.9553 | 0.9771 | 0.0000 | 28.0 |
| coupling_looseness | 0.9931 | 0.8563 | 0.9196 | 0.7934 | 0.0 |
| volute_erosion | 1.0000 | 0.9574 | 0.9783 | 0.0000 | 112.0 |
| wear_ring_clearance | 1.0000 | 0.9357 | 0.9668 | 0.0000 | 164.0 |

## A2 — Failure Prediction & RUL

| Scenario | Lead time (h) | RUL MAE early | RUL MAE late | Coverage | Missed rate | Brier |
|---|---:|---:|---:|---:|---:|---:|
| bearing_wear | 29.77 | 2.19 | 1.88 | 1.0000 | 0.0000 | 0.0608 |
| cavitation | 29.77 | 1.58 | 2.58 | 0.9000 | 0.0000 | 0.0244 |
| overheating | 32.77 | 0.87 | 1.08 | 1.0000 | 0.0000 | 0.0263 |
| seal_leakage | 26.77 | 1.09 | 1.76 | 1.0000 | 0.0000 | 0.0254 |
| suction_blockage | 35.77 | 4.58 | 3.44 | 1.0000 | 0.0000 | 0.1148 |
| shaft_misalignment | 32.77 | 2.83 | 0.63 | 1.0000 | 0.0000 | 0.0150 |
| coupling_looseness | 29.77 | 3.65 | 1.78 | 1.0000 | 0.0000 | 0.0685 |
| volute_erosion | 32.77 | 3.12 | 0.63 | 1.0000 | 0.0000 | 0.0270 |
| wear_ring_clearance | 29.77 | 1.43 | 3.58 | 0.9000 | 0.0000 | 0.0518 |

## Latency Benchmarks

| Measure | Median (ms) | 95th percentile (ms) | Worst (ms) | Target (ms) | Pass |
|---|---:|---:|---:|---:|---|
| sync_latency | 69.91 | 95.75 | 138.90 | 1000.0 | True |
| whatif_response | 19.52 | 23.57 | 27.20 | 2000.0 | True |

## Evaluation Scope & Limitations

- Runs: 10
- Seeds: [201, 202, 203, 204, 205, 206, 207, 208, 209, 210]
- Tuned on: validation (seeds 101..128)
- Limitation: Evaluated on synthetic centrifugal pump telemetry with randomized +/-15% run parameters across all 9 pump fault modes.
- Limitation: What-if load^3 and +2%/degC laws are chosen engineering assumptions.
