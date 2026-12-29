"""Slope uncertainty spread, heuristic RUL intervals, and forecast trajectory bands."""

from __future__ import annotations

from typing import Any

import numpy as np


def slope_uncertainty_spread(slope_low: float, slope_high: float) -> float:
    """Approximate standard deviation from a 90% slope confidence interval."""
    return max((float(slope_high) - float(slope_low)) / 3.29, 1e-9)


def rul_confidence_interval(
    current_index: float,
    slope_low: float,
    slope_high: float,
    limit: float = 1.0,
) -> tuple[float | None, float | None]:
    """Return (rul_low_h, rul_high_h) heuristic bounds from slope confidence interval."""
    if slope_low <= 0.0 or slope_high <= 0.0:
        return None, None
    left = max(0.0, float(limit) - float(current_index))
    return float(left / float(slope_high)), float(left / float(slope_low))


def trajectory_band(
    current_index: float,
    slope: float,
    slope_low: float,
    slope_high: float,
    hours: int = 48,
    max_index: float = 1.5,
) -> dict[str, Any]:
    """Project median, lower, and upper degradation trajectories over `hours` ahead."""
    if hours < 0:
        raise ValueError("hours must be non-negative")
    idx0 = float(current_index)
    t = np.arange(hours + 1, dtype=float)
    median_path = np.clip(idx0 + float(slope) * t, 0.0, max_index)
    low_path = np.clip(idx0 + max(0.0, float(slope_low)) * t, 0.0, max_index)
    high_path = np.clip(idx0 + max(0.0, float(slope_high)) * t, 0.0, max_index)
    return {
        "hours": [int(h) for h in t],
        "median_path": [round(float(v), 4) for v in median_path],
        "low_path": [round(float(v), 4) for v in low_path],
        "high_path": [round(float(v), 4) for v in high_path],
    }
