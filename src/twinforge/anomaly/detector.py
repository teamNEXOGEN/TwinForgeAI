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
    gain_f = float(gain)
    cap_f = float(cap)
    arr = np.abs(z_smooth.fillna(0.0).to_numpy(dtype=float))
    n_rows, n_cols = arr.shape
    rows = arr.tolist()
    state = [0.0] * n_cols
    out_rows: list[list[float]] = [None] * n_rows  # type: ignore[list-item]
    for t, r in enumerate(rows):
        row_out = [0.0] * n_cols
        for j in range(n_cols):
            v = r[j]
            s_j = state[j] + (gain_f * (v - threshold) if v > threshold else -0.45)
            if s_j < 0.0:
                s_j = 0.0
            elif s_j > cap_f:
                s_j = cap_f
            state[j] = s_j
            row_out[j] = s_j
        out_rows[t] = row_out
    return pd.DataFrame(np.asarray(out_rows, dtype=float), index=z_smooth.index, columns=z_smooth.columns)


def mask_residuals(
    residuals: pd.DataFrame,
    masked_signals: Sequence[str] | set[str] | None = None,
) -> pd.DataFrame:
    """Return a copy of residuals with faulty signal columns masked to NaN."""
    if not masked_signals:
        return residuals
    cols = [s for s in masked_signals if s in residuals.columns]
    if not cols:
        return residuals
    out = residuals.copy()
    out.loc[:, cols] = np.nan
    return out


def score(
    residuals: pd.DataFrame,
    sigma: Mapping[str, float],
    profile: Mapping[str, Any],
    masked_signals: Sequence[str] | set[str] | None = None,
) -> pd.DataFrame:
    """Compute per-component multivariate + causal CUSUM trailing anomaly scores.

    Combines univariate peak |z|, bounded causal CUSUM accumulation (k=0.5s), and
    a calibrated multivariate L2 energy score across a component's signals so small
    correlated or persistent slow deviations are detected early while remaining causal.
    Faulty sensors supplied via `masked_signals` are masked to NaN before scoring.
    """
    residuals = mask_residuals(residuals, masked_signals)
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

    z_arr = z.to_numpy(dtype=float)
    zcs_arr = z_cusum.to_numpy(dtype=float)
    zv_arr = z_vol.to_numpy(dtype=float)
    col_idx = {col: idx for idx, col in enumerate(sig_names)}

    out_cols: dict[str, np.ndarray] = {}
    n_rows = len(residuals)
    for comp, spec in profile["components"].items():
        idxs = [col_idx[s] for s in spec.get("signals", []) if s in col_idx]
        if not idxs:
            out_cols[comp] = np.full(n_rows, np.nan, dtype=float)
            continue

        zc_a = z_arr[:, idxs]
        zcs_a = zcs_arr[:, idxs]
        zv_a = zv_arr[:, idxs]
        valid_count = np.sum(~np.isnan(zc_a), axis=1)
        zc_filled = np.where(np.isnan(zc_a), 0.0, zc_a)
        zc_abs_max = np.where(valid_count > 0, np.max(np.abs(zc_filled), axis=1), np.nan)
        z_uni = np.where(
            valid_count > 0,
            np.maximum(np.maximum(zc_abs_max, np.max(zv_a, axis=1)), np.max(zcs_a, axis=1)),
            np.nan,
        )
        if len(idxs) >= 2:
            sum_sq = np.sum(zc_filled * zc_filled, axis=1) + np.sum(zv_a * zv_a, axis=1)
            denom = 1.0 + 0.25 * np.maximum(valid_count - 1, 0)
            z_multi = np.where(valid_count > 0, 1.55 * np.sqrt(sum_sq / denom), np.nan)
            out_cols[comp] = np.maximum(z_uni, z_multi)
        else:
            out_cols[comp] = z_uni
    return pd.DataFrame(out_cols, index=residuals.index)


def signed_z_scores(
    residuals: pd.DataFrame,
    sigma: Mapping[str, float],
    smooth: int = 15,
    profile: Mapping[str, Any] | None = None,
    masked_signals: Sequence[str] | set[str] | None = None,
) -> pd.DataFrame:
    """Compute trailing-median signed z-scores per signal (preserves direction)."""
    residuals = mask_residuals(residuals, masked_signals)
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
