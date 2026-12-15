"""Remaining Useful Life (RUL), degradation trajectory, coverage, and missed-failure metrics."""

from __future__ import annotations

from collections.abc import Sequence
import math
from typing import Any

import numpy as np


def _valid_pairs(
    predicted: Sequence[float | None],
    true: Sequence[float | None],
) -> tuple[np.ndarray, np.ndarray]:
    if len(predicted) != len(true):
        raise ValueError("predicted and true sequences must have the same length")
    p_vals: list[float] = []
    t_vals: list[float] = []
    for p, t in zip(predicted, true):
        if p is None or t is None:
            continue
        pf, tf = float(p), float(t)
        if math.isnan(pf) or math.isnan(tf) or math.isinf(pf) or math.isinf(tf):
            continue
        p_vals.append(pf)
        t_vals.append(tf)
    return np.asarray(p_vals, dtype=float), np.asarray(t_vals, dtype=float)


def rul_mae(
    predicted_rul: Sequence[float | None],
    true_rul: Sequence[float | None],
) -> float | None:
    """Compute Mean Absolute Error of RUL predictions, skipping 'no_trend'/None entries."""
    pred_arr, true_arr = _valid_pairs(predicted_rul, true_rul)
    if pred_arr.size == 0:
        return None
    return float(np.mean(np.abs(pred_arr - true_arr)))


def rul_signed_error(
    predicted_rul: Sequence[float | None],
    true_rul: Sequence[float | None],
) -> dict[str, float | int | None]:
    """Compute signed RUL error (predicted - true).

    Per blueprint Section 13.2, a positive signed error indicates a dangerously late
    warning (the predicted RUL is longer than the true remaining life).
    """
    pred_arr, true_arr = _valid_pairs(predicted_rul, true_rul)
    if pred_arr.size == 0:
        return {
            "mean_signed_error": None,
            "median_signed_error": None,
            "late_warning_fraction": None,
            "mae": None,
            "count": 0,
        }
    diff = pred_arr - true_arr
    return {
        "mean_signed_error": float(np.mean(diff)),
        "median_signed_error": float(np.median(diff)),
        "late_warning_fraction": float(np.mean(diff > 0)),
        "mae": float(np.mean(np.abs(diff))),
        "count": int(diff.size),
    }


def rul_early_late_mae(
    predicted_rul: Sequence[float | None],
    true_rul: Sequence[float | None],
    split_hours: float | None = None,
) -> dict[str, float | int | None]:
    """Split RUL MAE into early-stage (true_rul > split) and late-stage (true_rul <= split)."""
    pred_arr, true_arr = _valid_pairs(predicted_rul, true_rul)
    if pred_arr.size == 0:
        return {
            "split_hours": split_hours,
            "rul_mae_early": None,
            "rul_mae_late": None,
            "early_count": 0,
            "late_count": 0,
        }
    threshold = float(np.median(true_arr)) if split_hours is None else float(split_hours)
    early_mask = true_arr > threshold
    late_mask = ~early_mask
    early_mae = float(np.mean(np.abs(pred_arr[early_mask] - true_arr[early_mask]))) if early_mask.any() else None
    late_mae = float(np.mean(np.abs(pred_arr[late_mask] - true_arr[late_mask]))) if late_mask.any() else None
    return {
        "split_hours": threshold,
        "rul_mae_early": early_mae,
        "rul_mae_late": late_mae,
        "early_count": int(early_mask.sum()),
        "late_count": int(late_mask.sum()),
    }


def rul_coverage(
    rul_low: Sequence[float | None],
    rul_high: Sequence[float | None],
    true_rul: Sequence[float | None],
) -> float | None:
    """Share of true RUL values falling inside [rul_low, rul_high] (PS 7.3, Section 13.2)."""
    if not (len(rul_low) == len(rul_high) == len(true_rul)):
        raise ValueError("rul_low, rul_high, and true_rul must have the same length")
    covered = 0
    total = 0
    for lo, hi, tr in zip(rul_low, rul_high, true_rul):
        if lo is None or hi is None or tr is None:
            continue
        lof, hif, trf = float(lo), float(hi), float(tr)
        if any(math.isnan(x) or math.isinf(x) for x in (lof, hif, trf)):
            continue
        total += 1
        if min(lof, hif) <= trf <= max(lof, hif):
            covered += 1
    return float(covered / total) if total > 0 else None


def missed_failure_rate(run_results: Sequence[dict[str, Any]]) -> dict[str, int | float | None]:
    """Compute fraction of failure runs that received no valid warning before failure."""
    failure_runs = [r for r in run_results if r.get("failed", True)]
    if not failure_runs:
        return {"failure_runs": 0, "missed_failures": 0, "missed_failure_rate": None}
    missed = sum(1 for r in failure_runs if not r.get("warned_before_failure", False))
    return {
        "failure_runs": len(failure_runs),
        "missed_failures": missed,
        "missed_failure_rate": float(missed / len(failure_runs)),
    }


def trajectory_mae(
    predicted_index: Sequence[float | None] | np.ndarray,
    true_damage: Sequence[float | None] | np.ndarray,
) -> float | None:
    """Compute MAE between predicted degradation index trajectory and ground-truth damage."""
    pred_arr, true_arr = _valid_pairs(list(predicted_index), list(true_damage))
    if pred_arr.size == 0:
        return None
    return float(np.mean(np.abs(pred_arr - true_arr)))


def evaluate_rul(
    predicted_rul: Sequence[float | None],
    true_rul: Sequence[float | None],
    rul_low: Sequence[float | None] | None = None,
    rul_high: Sequence[float | None] | None = None,
    split_hours: float | None = None,
) -> dict[str, Any]:
    """Produce a combined A2 RUL evaluation summary."""
    pred_arr, true_arr = _valid_pairs(predicted_rul, true_rul)
    signed = rul_signed_error(predicted_rul, true_rul)
    stages = rul_early_late_mae(predicted_rul, true_rul, split_hours=split_hours)
    rmse = float(np.sqrt(np.mean((pred_arr - true_arr) ** 2))) if pred_arr.size > 0 else None
    cov = rul_coverage(rul_low, rul_high, true_rul) if (rul_low is not None and rul_high is not None) else None

    return {
        "mae": signed["mae"],
        "rmse": rmse,
        "mean_signed_error": signed["mean_signed_error"],
        "median_signed_error": signed["median_signed_error"],
        "late_warning_fraction": signed["late_warning_fraction"],
        "rul_mae_early": stages["rul_mae_early"],
        "rul_mae_late": stages["rul_mae_late"],
        "coverage": cov,
        "count": signed["count"],
    }
