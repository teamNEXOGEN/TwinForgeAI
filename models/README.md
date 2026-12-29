# TwinForgeAI Models (`models/`)

This directory stores the trained state-estimation baseline, healthy residual spreads, forecasting parameters, and training/validation report for the **Centrifugal Water Pump** (`centrifugal_pump_01`).

## Files

| File | Description | Source |
|---|---|---|
| `baseline_ridge.joblib` | Fitted per-signal `Ridge(alpha=1e-3)` baseline models | Generated via `Baseline.save("models")` |
| `baseline_meta.json` | Feature names, target health signals, regularization `alpha`, and training load range | Generated via `Baseline.save("models")` |
| `residual_sigma.json` | Per-signal healthy residual standard deviations ($\sigma$) computed on the separate healthy validation run (`seed=101`) | Generated from validation residuals |
| `forecast_params.json` | Anomaly detection (`z_alert`, `persist`, `smooth`), RUL trend (`window`, `min_index`, `horizon_h`), and stated what-if assumptions | Derived from `DEFAULT_PUMP_PROFILE` |
| `training_report.json` | Training & validation sample counts, seeds, and per-signal validation MAE, RMSE, and $R^2$ | Measured during training |
| `model_card.md` | Model architecture, operating envelope, assumptions, and honest limitations (PS §10 item 7) | Documentation |

## Zero-Leakage Training Rules (PS §4.5, Blueprint §4.2)

1. `Baseline` is fitted **exclusively on healthy training runs** (`seeds = [1, 2, 3]`) covering the operating load and ambient envelope.
2. Residual spread (`residual_sigma.json`) and validation metrics (`training_report.json`) are measured on a **separate healthy validation run** (`seed = 101`) so $\sigma$ is not optimistically underestimated.
3. Ground truth (`data/truth/`) and held-out test seeds (`seed >= 201`) are **never** accessed during training or model export.

## Loading the Saved Baseline

```python
from twinforge.state import Baseline

baseline = Baseline.load("models")
expected = baseline.expected(telemetry_df)
residuals = baseline.residuals(telemetry_df)
```
