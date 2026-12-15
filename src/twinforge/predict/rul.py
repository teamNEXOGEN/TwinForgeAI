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
    """Fit a robust Theil-Sen line over recent degradation-index samples."""
    arr = np.asarray(y_values, dtype=float)
    if len(arr) < 2:
        raise ValueError("At least 2 samples are required to fit Theil-Sen trend")
    if sample_seconds <= 0:
        raise ValueError("sample_seconds must be positive")

    x = np.arange(len(arr), dtype=float) * float(sample_seconds) / 3600.0
    step = max(1, len(arr) // 120)
    slope, intercept, lo, hi = theilslopes(arr[::step], x[::step], confidence)
    return {
        "slope": float(slope),
        "intercept": float(intercept),
        "slope_low": float(lo),
        "slope_high": float(hi),
    }


def estimate_rul(
    current_index: float,
    slope: float,
    slope_low: float,
    slope_high: float,
    limit: float = 1.0,
) -> dict[str, float | None]:
    """Estimate point RUL (hours) and range from current degradation index and slope bounds."""
    now = float(current_index)
    left = max(0.0, float(limit) - now)
    if slope <= 0.0 or slope_low <= 0.0:
        return {"rul_h": None, "rul_low_h": None, "rul_high_h": None}

    rul_h = left / float(slope)
    rul_low_h = left / float(slope_high) if slope_high > 0.0 else 0.0
    rul_high_h = left / float(slope_low)
    return {
        "rul_h": float(max(0.0, rul_h)),
        "rul_low_h": float(max(0.0, rul_low_h)),
        "rul_high_h": float(max(0.0, rul_high_h)),
    }


def health_from_index(index_value: float) -> float:
    """Convert degradation index [0..1+] to health percentage [0..100]."""
    return round(100.0 * max(0.0, 1.0 - float(index_value)), 1)
