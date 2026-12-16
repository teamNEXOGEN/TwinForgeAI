# TwinForgeAI Evaluation Summary

## A1 — Detection and Diagnosis

| Scenario | Precision | Recall | F1 | False alarms/day | Delay (min) |
|---|---:|---:|---:|---:|---:|
| healthy | N/A | N/A | N/A | 0.0000 | N/A |
| bearing_wear | 1.0000 | 0.9124 | 0.9542 | 0.0000 | 216.0 |
| cavitation | 1.0000 | 0.9525 | 0.9757 | 0.0000 | 119.0 |
| overheating | 1.0000 | 0.8933 | 0.9436 | 0.0000 | 255.0 |
| seal_leakage | 0.8895 | 1.0000 | 0.9415 | 0.7254 | 0.0 |

## A2 — Failure Prediction & RUL

| Scenario | Lead time (h) | RUL MAE early | RUL MAE late | Coverage | Missed rate | Brier |
|---|---:|---:|---:|---:|---:|---:|
| bearing_wear | 29.77 | 11.08 | 2.03 | 0.0000 | 0.0000 | 0.1875 |
| cavitation | 29.77 | 3.64 | 6.42 | 0.1000 | 0.0000 | 0.0000 |
| overheating | 32.77 | 3.25 | 4.20 | 0.1818 | 0.0000 | 0.0000 |
| seal_leakage | 26.77 | 8.18 | 3.46 | 0.0000 | 0.0000 | 0.1111 |

## Latency Benchmarks

| Measure | Median (ms) | 95th percentile (ms) | Worst (ms) | Target (ms) | Pass |
|---|---:|---:|---:|---:|---|
| sync_latency | 53.91 | 61.63 | 80.22 | 1000.0 | True |
| whatif_response | 17.41 | 24.19 | 27.91 | 2000.0 | True |

## Evaluation Scope & Limitations

- Runs: 5
- Seeds: [201, 202, 203, 204, 205]
- Tuned on: validation (seed 101)
- Limitation: Evaluated on synthetic centrifugal pump telemetry with randomized +/-15% run parameters.
- Limitation: What-if load^3 and +2%/degC laws are chosen engineering assumptions.
