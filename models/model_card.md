# Model Card — TwinForgeAI Centrifugal Water Pump Baseline & Forecaster

## 1. Model Overview

- **Asset**: Centrifugal Water Pump (`centrifugal_pump_01`)
- **Tasks**:
  1. **State Estimation & Anomaly Scoring (A1)**: Per-signal `Ridge(alpha=1e-3)` regression predicting expected healthy telemetry conditioned on operating context (`load`, `load^2`, `ambient_temp`), paired with causal trailing-median residual z-scoring and persistence gating.
  2. **Degradation & RUL Forecasting (A2)**: Causal 30-sample trailing-median degradation index $D(t) = \max_s |r_s(t)| / L_s$, extrapolated with a robust `Theil-Sen` line (`90%` slope CI) over the trailing `240`-sample window to produce point RUL, heuristic range (`rul_low_h`, `rul_high_h`), and horizon risk score.
  3. **What-If Simulation (A3)**: Copy-only hourly projection combining the trained healthy baseline with a stated engineering acceleration law ($\text{load\_factor}^{3.0} \times \max(0, 1 + 0.02 \cdot \Delta T_{\text{ambient}})$).

## 2. Signals & Components

- **Context inputs (`2`)**: `load` (`pu`), `ambient_temp` (`degC`)
- **Health signals (`9`)**: `vibration` (`mm/s`), `bearing_temp` (`degC`), `motor_temp` (`degC`), `suction_pressure` (`bar`), `discharge_pressure` (`bar`), `flow_rate` (`m3/h`), `rpm` (`rev/min`), `motor_current` (`A`), `seal_leakage` (`mL/min`)
- **Monitored components (`9`)**: `motor`, `coupling`, `shaft`, `bearing`, `impeller`, `volute_casing`, `wear_rings`, `mechanical_seal`, `suction_line`

## 3. Training & Validation Data

- **Training runs**: Healthy synthetic pump runs (`seeds = [1, 2, 3]`, 96 hours each at 60 s cadence) spanning the load (`~0.20–1.45 pu`) and ambient (`~15–42 °C`) operating range.
- **Validation run**: Separate healthy synthetic run (`seed = 101`, 48 hours) used to compute unbiased per-signal residual standard deviations (`residual_sigma.json`) and validation error metrics (`training_report.json`).
- **Leakage controls**: No fault labels, `damage`, `failed` flags, future timestamps, or held-out test runs (`seed >= 201`) are used in fitting or parameter storage.

## 4. Intended Use & Out-of-Scope Uses

- **Intended use**: Software-only digital twin monitoring, anomaly localization, RUL trend estimation, and maintenance decision support (`pending_engineer_review`).
- **Out of scope**: Unsupervised safety-critical trip control without human engineer review; claiming exact failure timestamps without uncertainty bounds.

## 5. Assumptions & Known Limitations (PS §10 item 7)

1. **Synthetic training & validation data**: Signals follow physics-based affinity and thermal equations with stochastic noise and ±15% per-run fault variation; real plant noise, sensor fouling, and unmodeled operating regimes may shift real-world error.
2. **Functional failure vs. physical collapse**: $D = 1.0$ denotes reaching a stated functional deviation limit (`limit_delta`), not physical destruction.
3. **Linear continuation assumption**: Theil-Sen trend extrapolation assumes recent degradation rate continues; sudden step faults or rapidly accelerating wear can cause early RUL overestimation.
4. **Heuristic uncertainty & uncalibrated risk**: Slope CI treats trailing samples as more independent than real sensor streams; horizon risk is a heuristic risk score until calibrated against validation run-to-failure outcomes.
5. **Chosen what-if law**: Load-cubed and `2%/°C` acceleration parameters are engineering assumptions disclosed on every what-if response, not learned causal coefficients.
