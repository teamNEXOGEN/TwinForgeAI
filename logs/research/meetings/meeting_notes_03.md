# Research Meeting Notes 03 — RUL Uncertainty, What-If Acceleration & Review Gate

- **Focus**: Prognostic lead time, non-mutating what-if counterfactuals, and stress-test readiness

## Decisions Recorded
1. **RUL Estimation**: Adopted trailing `240`-sample `Theil-Sen` regression with `90%` slope bounds once degradation index `D(t) >= 0.15` and lower slope bound `> 0`; outputs `no_trend` otherwise to suppress unstable early extrapolation.
2. **What-If Safety**: Implemented `whatif/` on deep copies of `TwinState.snapshot()` using `rate * load_factor^3.0 * max(0, 1 + 0.02 * delta_T_ambient)` capped at `1.50` (`extrapolating=True` above cap).
3. **Human Review Gate**: All maintenance optimizer outputs (`CHECK_SENSORS`, `REDUCE_LOAD_AND_REPAIR_NOW`, `SCHEDULE_REPAIR`, `INSPECT`, `CONTINUE_OPERATION`) default to `pending_engineer_review` with explicit numeric reasons and inspection steps.
