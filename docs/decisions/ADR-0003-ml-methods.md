# ADR-0003: Explainable ML & Rule-Based Decision Methods

- **Status**: Accepted
- **Date**: 2026-12-15

## Context

Judges and plant operators must understand within one minute why an alert fired, how RUL/risk was estimated, and what drove a maintenance recommendation.

## Decision

Use per-signal `Ridge(alpha=1e-3)` regression on operating context (`load`, `load^2`, `ambient_temp`), trailing-median residual z-scores with persistence gating, `Theil-Sen` robust trend extrapolation with heuristic slope CI, and deterministic ordered maintenance rules (`pending_engineer_review`).

## Consequences

- **Positive**: Works with healthy-only training data (no large labeled run-to-failure corpus required), fast (< 50 ms per cycle), transparent reasons on every alert/action, and easy to audit.
- **Trade-off**: Ridge only captures polynomial context terms we supply, and Theil-Sen assumes linear continuation of the recent degradation trend.
