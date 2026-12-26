# Prognostics Ensemble & Conformal Calibration Ablation (Held-Out Seeds)

Evaluated on 36 unseen held-out test episodes (4 seeds x 9 pump faults; zero training/calibration leakage).

| Stage | MAE (h) | Signed Err (h) | Late Frac | Bearing Late Frac | PH (h) | Alpha-Lambda | Rel Acc | Cov 90% | ECE | Comp ECE | Brier | Late Decisions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `0_baseline_gbdt_p50_isotonic` | 2.49 | +0.92 | 0.624 | 0.843 | 20.29 | 0.716 | 0.775 | 0.946 | 0.0690 | 0.0889 | 0.0656 | 19/36 |
| `1_kalman_state_space_only` | 36.61 | +28.01 | 0.274 | 0.266 | 5.71 | 0.250 | 0.450 | 0.611 | 0.0851 | 0.1103 | 0.1372 | 1/36 |
| `2_ensemble_gbdt_plus_kalman` | 2.63 | +1.00 | 0.619 | 0.819 | 17.21 | 0.705 | 0.768 | 0.944 | 0.0697 | 0.0894 | 0.0678 | 18/36 |
| `3_plus_asymmetric_loss_bias` | 2.47 | -0.32 | 0.412 | 0.337 | 20.42 | 0.686 | 0.765 | 0.941 | 0.0570 | 0.0774 | 0.0668 | 12/36 |
| `4_plus_p20_decision_rul` | 2.47 | -0.32 | 0.412 | 0.337 | 20.42 | 0.686 | 0.765 | 0.941 | 0.0570 | 0.0774 | 0.0668 | 12/36 |
| `5_plus_conformal_risk_cal` | 2.47 | -0.32 | 0.412 | 0.337 | 20.42 | 0.686 | 0.765 | 0.941 | 0.0819 | 0.0963 | 0.0777 | 12/36 |
