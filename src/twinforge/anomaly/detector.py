"""Residual-based anomaly scoring with persistence and causal trailing windows."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd

from .causal import trace_causal_fault
from .failure_rules import match_failure_modes


def _effective_sigma(
    sig_names: Sequence[str],
    sigma: Mapping[str, float],
    profile: Mapping[str, Any] | None = None,
) -> pd.Series:
    """Floor signal noise std at a tiny operational fraction of limit_delta to avoid micro-noise alarms."""
    signals_cfg = profile.get("signals", {}) if profile else {}
    vals: dict[str, float] = {}
    for col in sig_names:
        base = max(float(sigma[col]), 1e-6)
        spec = signals_cfg.get(col, {})
        if isinstance(spec, Mapping) and "limit_delta" in spec:
            op_floor = 0.020 * float(spec["limit_delta"])
            base = max(base, op_floor)
        vals[col] = base
    return pd.Series(vals, dtype=float)


def causal_cusum(
    z_smooth: pd.DataFrame,
    k: float = 0.5,
    baseline_slack: float = 1.85,
    gain: float = 0.25,
    cap: float = 8.0,
) -> pd.DataFrame:
    """Causal bounded one-sided CUSUM accumulator on smoothed |z| for slow incipient drift.

    At each step t (using past-only values), positive excess |z_t| - (baseline_slack + k)
    builds evidence up to `cap`, while quiescent periods decay toward zero.
    """
    threshold = float(baseline_slack) + float(k)
    arr = np.abs(z_smooth.fillna(0.0).to_numpy(dtype=float))
    out = np.zeros_like(arr, dtype=float)
    state = np.zeros(arr.shape[1], dtype=float)
    for t in range(arr.shape[0]):
        delta = np.where(
            arr[t] > threshold,
            gain * (arr[t] - threshold),
            -0.45,
        )
        state = np.clip(state + delta, 0.0, float(cap))
        out[t] = state
    return pd.DataFrame(out, index=z_smooth.index, columns=z_smooth.columns)


def score(
    residuals: pd.DataFrame,
    sigma: Mapping[str, float],
    profile: Mapping[str, Any],
) -> pd.DataFrame:
    """Compute per-component multivariate + causal CUSUM trailing anomaly scores.

    Combines univariate peak |z|, bounded causal CUSUM accumulation (k=0.5s), and
    a calibrated multivariate L2 energy score across a component's signals so small
    correlated or persistent slow deviations are detected early while remaining causal.
    """
    cfg = profile["anomaly"]
    smooth = max(1, int(cfg.get("smooth", 15)))
    min_periods = min(5, smooth)

    sig_names = [col for col in residuals.columns if col in sigma]
    if not sig_names:
        raise ValueError("residuals and sigma share no common signal columns")

    sigma_series = _effective_sigma(sig_names, sigma, profile=profile)
    z_raw = residuals[sig_names] / sigma_series
    z = z_raw.rolling(smooth, min_periods=min_periods).median()
    z_cusum = causal_cusum(z)
    # Causal excess volatility catches oscillatory faults (coupling looseness, cavitation jitter)
    # while staying near zero under steady or smoothly varying healthy loads.
    z_vol = (z_raw.rolling(smooth, min_periods=min_periods).std().fillna(0.0) - 2.4).clip(lower=0.0) * 1.4

    out = pd.DataFrame(index=residuals.index)
    for comp, spec in profile["components"].items():
        comp_signals = [s for s in spec.get("signals", []) if s in z.columns]
        if not comp_signals:
            out[comp] = np.nan
            continue

        zc = z[comp_signals]
        zcs = z_cusum[comp_signals]
        zv = z_vol[comp_signals]
        z_uni = np.maximum(np.maximum(zc.abs().max(axis=1), zv.max(axis=1)), zcs.max(axis=1))
        valid_count = zc.notna().sum(axis=1)
        if len(comp_signals) >= 2:
            sum_sq = zc.fillna(0.0).pow(2).sum(axis=1) + zv.pow(2).sum(axis=1)
            denom = 1.0 + 0.25 * (valid_count - 1).clip(lower=0)
            z_multi = 1.55 * np.sqrt(sum_sq / denom)
            z_multi = z_multi.where(valid_count > 0, np.nan)
            out[comp] = np.maximum(z_uni, z_multi)
        else:
            out[comp] = z_uni
    return out


def signed_z_scores(
    residuals: pd.DataFrame,
    sigma: Mapping[str, float],
    smooth: int = 15,
    profile: Mapping[str, Any] | None = None,
) -> pd.DataFrame:
    """Compute trailing-median signed z-scores per signal (preserves direction)."""
    window = max(1, int(smooth))
    min_periods = min(5, window)
    sig_names = [col for col in residuals.columns if col in sigma]
    if not sig_names:
        raise ValueError("residuals and sigma share no common signal columns")

    sigma_series = _effective_sigma(sig_names, sigma, profile=profile)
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

    return trace_causal_fault(active_list, profile=profile)["likely_source"]
