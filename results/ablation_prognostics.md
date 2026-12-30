# Prognostics Ensemble & Conformal Calibration Ablation (Held-Out Seeds)

Evaluated on 36 unseen held-out test episodes (4 seeds x 9 pump faults; zero training/calibration leakage).

| Stage | MAE (h) | Signed Err (h) | Late Frac | Bearing Late Frac | PH (h) | Alpha-Lambda | Rel Acc | Cov 90% | ECE | Comp ECE | Brier | Late Decisions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `0_baseline_gbdt_p50_isotonic` | 2.52 | +0.89 | 0.623 | 0.760 | 19.83 | 0.705 | 0.779 | 0.936 | 0.0612 | 0.0772 | 0.0747 | 10/36 |
| `1_kalman_state_space_only` | 5.22 | -1.58 | 0.255 | 0.344 | 9.06 | 0.391 | 0.561 | 0.493 | 0.0299 | 0.0689 | 0.0736 | 1/36 |
| `2_ensemble_gbdt_plus_kalman` | 2.41 | +0.48 | 0.565 | 0.536 | 22.58 | 0.717 | 0.781 | 0.937 | 0.0592 | 0.0745 | 0.0655 | 8/36 |
| `3_plus_asymmetric_loss_bias` | 2.45 | -0.69 | 0.385 | 0.304 | 20.72 | 0.672 | 0.762 | 0.930 | 0.0522 | 0.0674 | 0.0638 | 5/36 |
| `4_plus_p20_decision_rul` | 2.45 | -0.69 | 0.385 | 0.304 | 20.72 | 0.672 | 0.762 | 0.930 | 0.0522 | 0.0674 | 0.0638 | 3/36 |
| `5_plus_conformal_risk_cal` | 2.45 | -0.69 | 0.385 | 0.304 | 20.72 | 0.672 | 0.762 | 0.930 | 0.0493 | 0.0681 | 0.0661 | 3/36 |
