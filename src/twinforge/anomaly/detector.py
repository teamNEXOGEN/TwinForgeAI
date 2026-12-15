"""Residual-based anomaly scoring with persistence and causal trailing windows."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd

from .failure_rules import match_failure_modes


def score(
    residuals: pd.DataFrame,
    sigma: Mapping[str, float],
    profile: Mapping[str, Any],
) -> pd.DataFrame:
    """Compute per-component trailing-median absolute z-scores from residuals.

    Uses only trailing windows so future observations never influence earlier scores.
    """
    cfg = profile["anomaly"]
    smooth = max(1, int(cfg.get("smooth", 15)))
    min_periods = min(5, smooth)

    sig_names = [col for col in residuals.columns if col in sigma]
    if not sig_names:
        raise ValueError("residuals and sigma share no common signal columns")

    sigma_series = pd.Series(
        {col: max(float(sigma[col]), 1e-6) for col in sig_names},
        dtype=float,
    )
    z = residuals[sig_names] / sigma_series
    z = z.rolling(smooth, min_periods=min_periods).median()

    out = pd.DataFrame(index=residuals.index)
    for comp, spec in profile["components"].items():
        comp_signals = [s for s in spec.get("signals", []) if s in z.columns]
        if comp_signals:
            out[comp] = z[comp_signals].abs().max(axis=1)
        else:
            out[comp] = np.nan
    return out


def signed_z_scores(
    residuals: pd.DataFrame,
    sigma: Mapping[str, float],
    smooth: int = 15,
) -> pd.DataFrame:
    """Compute trailing-median signed z-scores per signal (preserves direction)."""
    window = max(1, int(smooth))
    min_periods = min(5, window)
    sig_names = [col for col in residuals.columns if col in sigma]
    if not sig_names:
        raise ValueError("residuals and sigma share no common signal columns")

    sigma_series = pd.Series(
        {col: max(float(sigma[col]), 1e-6) for col in sig_names},
        dtype=float,
    )
    z = residuals[sig_names] / sigma_series
    return z.rolling(window, min_periods=min_periods).median()


def alerts(scores: pd.DataFrame, profile: Mapping[str, Any]) -> pd.DataFrame:
    """Trigger component alerts only after persist consecutive samples exceed z_alert."""
    cfg = profile["anomaly"]
    z_alert = float(cfg.get("z_alert", 4.0))
    persist = max(1, int(cfg.get("persist", 10)))

    over = (scores > z_alert).astype(int)
    return over.rolling(persist, min_periods=persist).sum() == persist


def detect_spikes(
    values: pd.DataFrame,
    max_step_delta: Mapping[str, float] | float,
) -> pd.DataFrame:
    """Flag single-step rate-of-change spikes per signal (causal backward diff)."""
    diff = values.diff().abs()
    flags = pd.DataFrame(False, index=values.index, columns=values.columns)
    for col in values.columns:
        limit = (
            float(max_step_delta[col])
            if isinstance(max_step_delta, Mapping) and col in max_step_delta
            else (None if isinstance(max_step_delta, Mapping) else float(max_step_delta))
        )
        if limit is not None:
            flags[col] = diff[col] > limit
    return flags


def diagnose(
    active: Sequence[str],
    profile: Mapping[str, Any],
    signed_z: Mapping[str, float] | None = None,
) -> str | None:
    """Return the most likely source component (signature-aware + upstream-first heuristic)."""
    active_list = list(active)
    if not active_list:
        return None

    if signed_z is not None:
        candidates = match_failure_modes(signed_z)
        for cand in candidates:
            if cand["likely_component"] in active_list and len(cand["matched_signals"]) >= 2:
                return str(cand["likely_component"])

    components = profile.get("components", {})
    downstream = {
        dest
        for comp in active_list
        for dest in components.get(comp, {}).get("feeds", [])
    }
    roots = [comp for comp in active_list if comp not in downstream]
    return (roots or active_list or [None])[0]
