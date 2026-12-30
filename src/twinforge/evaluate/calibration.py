"""Probability calibration metrics: Brier score, reliability bins, and ECE (PS 7.3)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np


def _validate_prob_outcome(
    probs: Sequence[float] | np.ndarray,
    outcomes: Sequence[Any] | np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    p = np.asarray(probs, dtype=float)
    y = np.asarray(outcomes, dtype=float)
    if p.ndim != 1 or y.ndim != 1 or len(p) != len(y):
        raise ValueError("probs and outcomes must be 1D sequences of equal length")
    if len(p) == 0:
        raise ValueError("probs and outcomes must not be empty")
    valid = ~np.isnan(p) & ~np.isnan(y)
    if not np.any(valid):
        raise ValueError("probs and outcomes contain no valid pairs")
    p_valid = np.clip(p[valid], 0.0, 1.0)
    y_valid = y[valid]
    return p_valid, y_valid


def brier_score(
    probs: Sequence[float] | np.ndarray,
    outcomes: Sequence[Any] | np.ndarray,
) -> float:
    """Compute Brier score: mean((p - outcome)^2). Lower is better."""
    p, y = _validate_prob_outcome(probs, outcomes)
    return float(np.mean((p - y) ** 2))


def reliability_bins(
    probs: Sequence[float] | np.ndarray,
    outcomes: Sequence[Any] | np.ndarray,
    n_bins: int = 10,
) -> list[dict[str, float | int | None]]:
    """Bucket predicted risk probabilities and compare with observed event frequencies."""
    if n_bins <= 0:
        raise ValueError("n_bins must be positive")
    p, y = _validate_prob_outcome(probs, outcomes)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    bins: list[dict[str, float | int | None]] = []

    for idx in range(n_bins):
        lo, hi = float(edges[idx]), float(edges[idx + 1])
        if idx == n_bins - 1:
            mask = (p >= lo) & (p <= hi)
        else:
            mask = (p >= lo) & (p < hi)
        count = int(mask.sum())
        if count == 0:
            bins.append(
                {
                    "bin_lower": round(lo, 4),
                    "bin_upper": round(hi, 4),
                    "count": 0,
                    "mean_predicted_prob": None,
                    "observed_frequency": None,
                    "abs_gap": None,
                }
            )
        else:
            mean_p = float(np.mean(p[mask]))
            obs_f = float(np.mean(y[mask]))
            bins.append(
                {
                    "bin_lower": round(lo, 4),
                    "bin_upper": round(hi, 4),
                    "count": count,
                    "mean_predicted_prob": mean_p,
                    "observed_frequency": obs_f,
                    "abs_gap": float(abs(obs_f - mean_p)),
                }
            )
    return bins


def expected_calibration_error(
    probs: Sequence[float] | np.ndarray,
    outcomes: Sequence[Any] | np.ndarray,
    n_bins: int = 10,
) -> float:
    """Compute Expected Calibration Error (ECE) across reliability bins."""
    p, y = _validate_prob_outcome(probs, outcomes)
    bins = reliability_bins(p, y, n_bins=n_bins)
    total = len(p)
    ece = sum(
        (b["count"] / total) * float(b["abs_gap"])
        for b in bins
        if b["count"] > 0 and b["abs_gap"] is not None
    )
    return float(ece)


def calibration_summary(
    probs: Sequence[float] | np.ndarray,
    outcomes: Sequence[Any] | np.ndarray,
    n_bins: int = 10,
) -> dict[str, Any]:
    """Return full probability calibration diagnostics (Brier, ECE, bins, base rate)."""
    p, y = _validate_prob_outcome(probs, outcomes)
    return {
        "brier_score": float(np.mean((p - y) ** 2)),
        "ece": expected_calibration_error(p, y, n_bins=n_bins),
        "base_rate": float(np.mean(y)),
        "mean_predicted_prob": float(np.mean(p)),
        "count": int(len(p)),
        "bins": reliability_bins(p, y, n_bins=n_bins),
    }
