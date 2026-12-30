"""Theil-Sen slope fitting and Remaining Useful Life (RUL) estimation."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
from scipy.stats import theilslopes


def fit_theilsen_trend(
    y_values: Sequence[float] | np.ndarray,
    sample_seconds: float = 60.0,
    confidence: float = 0.90,
) -> dict[str, float]:
    """Fit a robust Theil-Sen line with autocorrelation-adjusted slope confidence bounds."""
    arr = np.asarray(y_values, dtype=float)
    if len(arr) < 2:
        raise ValueError("At least 2 samples are required to fit Theil-Sen trend")
    if sample_seconds <= 0:
        raise ValueError("sample_seconds must be positive")

    x = np.arange(len(arr), dtype=float) * float(sample_seconds) / 3600.0
    step = max(1, len(arr) // 120)
    slope, intercept, lo, hi = theilslopes(arr[::step], x[::step], confidence)

    # Adjust confidence interval for effective correlation length of rolling-median index (~15 samples)
    eff_corr = max(1.0, 15.0 / float(step))
    inflate = float(np.sqrt(eff_corr)) if len(arr) >= 60 else 1.0
    lo_adj = float(slope) - (float(slope) - float(lo)) * inflate
    hi_adj = float(slope) + (float(hi) - float(slope)) * inflate

    return {
        "slope": float(slope),
        "intercept": float(intercept),
        "slope_low": float(lo_adj),
        "slope_high": float(hi_adj),
    }


def estimate_rul(
    current_index: float,
    slope: float,
    slope_low: float,
    slope_high: float,
    limit: float = 1.0,
    min_index: float = 0.15,
) -> dict[str, float | str | None]:
    """Estimate point RUL (hours) and range from current degradation index and slope bounds.

    Returns ``None`` quantiles with ``reason`` equal to ``'healthy'`` (below
    ``min_index``) or ``'no_trend'`` (non-positive slope) rather than a default
    numeric placeholder.
    """
    now = float(current_index)
    left = max(0.0, float(limit) - now)
    if slope <= 0.0:
        reason = "healthy" if now < float(min_index) else "no_trend"
        return {"rul_h": None, "rul_low_h": None, "rul_high_h": None, "reason": reason}

    rul_h = left / float(slope)
    eff_hi = float(slope_high) if float(slope_high) > 0.0 else float(slope) * 1.5
    eff_lo = float(slope_low) if float(slope_low) > 0.0 else float(slope) * 0.4
    rul_low_h = left / eff_hi
    rul_high_h = left / eff_lo
    return {
        "rul_h": float(max(0.0, rul_h)),
        "rul_low_h": float(max(0.0, min(rul_low_h, rul_h))),
        "rul_high_h": float(max(rul_h, rul_high_h)),
        "reason": "degrading",
    }


def health_from_index(index_value: float) -> float:
    """Convert degradation index [0..1+] to health percentage [0..100]."""
    return round(100.0 * max(0.0, 1.0 - float(index_value)), 1)
