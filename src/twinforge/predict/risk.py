"""Failure risk estimation within a prediction horizon."""

from __future__ import annotations

import numpy as np

from .uncertainty import slope_uncertainty_spread


def failure_risk_in_horizon(
    current_index: float,
    slope: float,
    slope_low: float,
    slope_high: float,
    horizon_h: float = 24.0,
    limit: float = 1.0,
    draws: int = 2000,
    seed: int = 0,
) -> float:
    """Estimate fraction of plausible slopes reaching the functional limit inside horizon_h."""
    if horizon_h <= 0:
        raise ValueError("horizon_h must be positive")
    if draws <= 0:
        raise ValueError("draws must be positive")

    left = max(0.0, float(limit) - float(current_index))
    if left <= 0.0:
        return 1.0

    spread = slope_uncertainty_spread(slope_low, slope_high)
    slopes = np.random.default_rng(seed).normal(float(slope), spread, int(draws))
    return float(np.mean(slopes * float(horizon_h) >= left))


def risk_level_label(risk_score: float | None) -> str:
    """Categorize a risk score into human-readable severity labels."""
    if risk_score is None:
        return "no_trend"
    val = float(risk_score)
    if val >= 0.70:
        return "critical"
    if val >= 0.40:
        return "high"
    if val >= 0.15:
        return "moderate"
    return "low"
