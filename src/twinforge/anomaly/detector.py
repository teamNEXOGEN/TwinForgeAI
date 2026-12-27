"""Residual-based anomaly scoring with Ledoit-Wolf Mahalanobis, EWMA/CUSUM, and ARL calibration."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import math
from typing import Any

import numpy as np
import pandas as pd

try:
    from scipy.signal import lfilter as _lfilter
    from scipy.stats import chi2 as _chi2_dist
except Exception:  # pragma: no cover
    _chi2_dist = None
    _lfilter = None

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


def chi2_threshold(df: int, target_false_alarm_rate: float = 3.0e-5) -> float:
    """Compute the exact chi-square quantile for dimension `df` and false-alarm rate."""
    dof = max(1, int(df))
    far = min(max(float(target_false_alarm_rate), 1e-12), 0.25)
    if _chi2_dist is not None:
        return float(_chi2_dist.ppf(1.0 - far, df=dof))
    # Wilson-Hilferty normal approximation fallback if scipy is unavailable
    z_a = math.sqrt(2.0 * math.log(1.0 / far))
    t = 1.0 - 2.0 / (9.0 * dof) + z_a * math.sqrt(2.0 / (9.0 * dof))
    return float(dof * max(0.1, t) ** 3)


def causal_ewma(
    z_raw: pd.DataFrame,
    alpha: float = 0.15,
    adjust_std: bool = True,
    innovation_clip: float = 6.0,
) -> pd.DataFrame:
    """Strictly causal EWMA on per-signal standardized residuals for small persistent shifts.

    Missing values (`NaN`) decay state toward zero while keeping missing output entries NaN.
    `innovation_clip` bounds single-step outliers so isolated spikes cannot hold state elevated
    for multiple samples, while sustained small/medium shifts accumulate cleanly.
    """
    lam = min(max(float(alpha), 1e-3), 1.0)
    scale = math.sqrt(lam / (2.0 - lam)) if adjust_std else 1.0
    clip_lim = float(innovation_clip) if innovation_clip is not None else None
    arr = z_raw.to_numpy(dtype=float)
    n_rows, n_cols = arr.shape
    if n_rows == 0 or n_cols == 0:
        return pd.DataFrame(np.empty_like(arr), index=z_raw.index, columns=z_raw.columns)

    has_nan = bool(np.isnan(arr).any())
    if not has_nan and _lfilter is not None:
        clipped = np.clip(arr, -clip_lim, clip_lim) if (clip_lim is not None and clip_lim > 0.0) else arr
        out = _lfilter([lam], [1.0, -(1.0 - lam)], clipped, axis=0) / scale
        return pd.DataFrame(out, index=z_raw.index, columns=z_raw.columns)

    out = np.full((n_rows, n_cols), np.nan, dtype=float)
    state = np.zeros(n_cols, dtype=float)

    for t in range(n_rows):
        row = arr[t]
        for j in range(n_cols):
            val = row[j]
            if np.isnan(val):
                state[j] *= 1.0 - lam
                continue
            v = float(val)
            if clip_lim is not None and clip_lim > 0.0:
                if v > clip_lim:
                    v = clip_lim
                elif v < -clip_lim:
                    v = -clip_lim
            state[j] = lam * v + (1.0 - lam) * state[j]
            out[t, j] = state[j] / scale
    return pd.DataFrame(out, index=z_raw.index, columns=z_raw.columns)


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


def causal_two_sided_cusum(
    z_raw: pd.DataFrame,
    k: float = 0.5,
    gain: float = 0.14,
    cap: float = 8.0,
    innovation_clip: float = 6.0,
) -> pd.DataFrame:
    """Two-sided per-signal tabular CUSUM on standardized residuals for small sustained shifts."""
    k_f = float(k)
    decay_k = 0.5 * k_f
    gain_f = float(gain)
    cap_f = float(cap)
    clip_lim = float(innovation_clip) if innovation_clip is not None else 0.0
    use_clip = innovation_clip is not None and clip_lim > 0.0
    arr = z_raw.to_numpy(dtype=float)
    n_rows, n_cols = arr.shape
    rows = arr.tolist()
    pos = [0.0] * n_cols
    neg = [0.0] * n_cols
    nan_val = float("nan")
    out_rows: list[list[float]] = [None] * n_rows  # type: ignore[list-item]

    for t, row in enumerate(rows):
        out_row = [nan_val] * n_cols
        for j in range(n_cols):
            v = row[j]
            if v != v:  # NaN check in pure Python float
                pj = pos[j] - decay_k
                nj = neg[j] - decay_k
                pos[j] = pj if pj > 0.0 else 0.0
                neg[j] = nj if nj > 0.0 else 0.0
                continue
            if use_clip:
                if v > clip_lim:
                    v = clip_lim
                elif v < -clip_lim:
                    v = -clip_lim
            pj = pos[j] + gain_f * (v - k_f)
            if pj <= 0.0:
                pj = 0.0
            elif pj > cap_f:
                pj = cap_f
            nj = neg[j] + gain_f * (-v - k_f)
            if nj <= 0.0:
                nj = 0.0
            elif nj > cap_f:
                nj = cap_f
            pos[j] = pj
            neg[j] = nj
            out_row[j] = pj if pj >= nj else nj
        out_rows[t] = out_row
    return pd.DataFrame(np.asarray(out_rows, dtype=float), index=z_raw.index, columns=z_raw.columns)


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


def _extract_submatrix_precision(
    target_signals: Sequence[str],
    cov_signals: Sequence[str] | None,
    precision_matrix: np.ndarray | None,
    covariance_matrix: np.ndarray | None,
) -> np.ndarray:
    """Return marginal precision matrix Sigma_{S,S}^{-1} for `target_signals`, falling back to I."""
    p = len(target_signals)
    if p == 0:
        return np.zeros((0, 0), dtype=float)
    if not cov_signals or not all(s in cov_signals for s in target_signals):
        return np.eye(p, dtype=float)

    cov = covariance_matrix
    if cov is None and precision_matrix is not None:
        try:
            cov = np.linalg.pinv(np.asarray(precision_matrix, dtype=float))
        except np.linalg.LinAlgError:
            cov = None
    if cov is None:
        return np.eye(p, dtype=float)

    idxs = [list(cov_signals).index(s) for s in target_signals]
    sub_cov = np.asarray(cov, dtype=float)[np.ix_(idxs, idxs)]
    try:
        return np.linalg.inv(sub_cov + 1e-6 * np.eye(p))
    except np.linalg.LinAlgError:
        return np.linalg.pinv(sub_cov)


def _score_l2_legacy(
    residuals: pd.DataFrame,
    sigma: Mapping[str, float],
    profile: Mapping[str, Any],
) -> pd.DataFrame:
    """Legacy L2 residual energy + coarse CUSUM scorer retained for ablation comparison."""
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


def _score_mahalanobis(
    residuals: pd.DataFrame,
    sigma: Mapping[str, float],
    profile: Mapping[str, Any],
    *,
    precision_matrix: np.ndarray | None = None,
    cov_signals: Sequence[str] | None = None,
    covariance_matrix: np.ndarray | None = None,
) -> pd.DataFrame:
    """Ledoit-Wolf Mahalanobis + chi-square threshold + per-signal EWMA/CUSUM scorer."""
    cfg = profile["anomaly"]
    smooth = max(1, int(cfg.get("smooth", 10)))
    min_periods = min(5, smooth)
    z_alert = float(cfg.get("z_alert", 4.0))
    target_far = float(cfg.get("target_false_alarm_rate", 3.0e-5))
    ewma_alpha = float(cfg.get("ewma_alpha", 0.15))
    cusum_k = float(cfg.get("cusum_k", 0.5))

    sig_names = [col for col in residuals.columns if col in sigma]
    if not sig_names:
        raise ValueError("residuals and sigma share no common signal columns")

    sigma_series = _effective_sigma(sig_names, sigma, profile=profile)
    z_raw = residuals[sig_names] / sigma_series
    z_ewma = causal_ewma(z_raw, alpha=ewma_alpha, adjust_std=True, innovation_clip=6.0)
    z_cusum = causal_two_sided_cusum(z_raw, k=cusum_k, gain=0.14, cap=8.0, innovation_clip=6.0)
    z_med = z_raw.rolling(smooth, min_periods=min_periods).median()
    # Combine EWMA (sensitive to small sustained shifts) with excess volatility for jitter faults
    z_vol = (z_raw.rolling(smooth, min_periods=min_periods).std().fillna(0.0) - 2.4).clip(lower=0.0) * 1.4

    zew_arr = z_ewma.to_numpy(dtype=float)
    zmed_arr = z_med.to_numpy(dtype=float)
    zcs_arr = z_cusum.to_numpy(dtype=float)
    zv_arr = z_vol.to_numpy(dtype=float)
    col_idx = {col: idx for idx, col in enumerate(sig_names)}

    out_cols: dict[str, np.ndarray] = {}
    n_rows = len(residuals)
    prec_cache: dict[tuple[str, ...], tuple[np.ndarray, float]] = {}

    for comp, spec in profile["components"].items():
        comp_sigs = [s for s in spec.get("signals", []) if s in col_idx]
        if not comp_sigs:
            out_cols[comp] = np.full(n_rows, np.nan, dtype=float)
            continue

        idxs = [col_idx[s] for s in comp_sigs]
        ew_sub = zew_arr[:, idxs]
        med_sub = zmed_arr[:, idxs]
        cs_sub = zcs_arr[:, idxs]
        vol_sub = zv_arr[:, idxs]

        valid_mask = ~np.isnan(ew_sub)
        blended = np.where(
            valid_mask & ~np.isnan(med_sub),
            np.where(np.abs(ew_sub) >= np.abs(med_sub), ew_sub, med_sub),
            np.where(valid_mask, ew_sub, 0.0),
        )

        # Fast vectorized grouping by missingness bitmask (O(1) NumPy work for no-NaN slices)
        if bool(valid_mask.all()):
            sub_sigs = tuple(comp_sigs)
            if sub_sigs not in prec_cache:
                p_mat = _extract_submatrix_precision(
                    sub_sigs, cov_signals, precision_matrix, covariance_matrix
                )
                c_thr = chi2_threshold(len(sub_sigs), target_false_alarm_rate=target_far)
                prec_cache[sub_sigs] = (p_mat, c_thr)
            p_mat, c_thr = prec_cache[sub_sigs]
            d2 = np.maximum(0.0, np.einsum("ti,ij,tj->t", blended, p_mat, blended))
            s_maha = z_alert * np.sqrt(d2 / max(c_thr, 1e-9))
            cs_max = np.max(np.where(np.isnan(cs_sub), 0.0, cs_sub), axis=1)
            vol_max = np.max(np.where(np.isnan(vol_sub), 0.0, vol_sub), axis=1)
            out_cols[comp] = np.maximum(s_maha, np.maximum(cs_max, vol_max))
            continue

        scores_comp = np.full(n_rows, np.nan, dtype=float)
        bit_weights = (1 << np.arange(len(comp_sigs), dtype=np.int64))
        bitmasks = valid_mask.astype(np.int64) @ bit_weights
        for bitmask in np.unique(bitmasks):
            if bitmask == 0:
                continue
            pat = tuple(i for i in range(len(comp_sigs)) if (int(bitmask) >> i) & 1)
            row_idx_arr = np.flatnonzero(bitmasks == bitmask)
            sub_sigs = tuple(comp_sigs[i] for i in pat)
            if sub_sigs not in prec_cache:
                p_mat = _extract_submatrix_precision(
                    sub_sigs, cov_signals, precision_matrix, covariance_matrix
                )
                c_thr = chi2_threshold(len(sub_sigs), target_false_alarm_rate=target_far)
                prec_cache[sub_sigs] = (p_mat, c_thr)
            p_mat, c_thr = prec_cache[sub_sigs]

            vec = blended[np.ix_(row_idx_arr, list(pat))]
            d2 = np.maximum(0.0, np.einsum("ti,ij,tj->t", vec, p_mat, vec))
            s_maha = z_alert * np.sqrt(d2 / max(c_thr, 1e-9))

            cs_max = np.max(np.where(np.isnan(cs_sub[np.ix_(row_idx_arr, list(pat))]), 0.0, cs_sub[np.ix_(row_idx_arr, list(pat))]), axis=1)
            vol_max = np.max(np.where(np.isnan(vol_sub[np.ix_(row_idx_arr, list(pat))]), 0.0, vol_sub[np.ix_(row_idx_arr, list(pat))]), axis=1)
            scores_comp[row_idx_arr] = np.maximum(s_maha, np.maximum(cs_max, vol_max))

        out_cols[comp] = scores_comp

    return pd.DataFrame(out_cols, index=residuals.index)


def score(
    residuals: pd.DataFrame,
    sigma: Mapping[str, float],
    profile: Mapping[str, Any],
    masked_signals: Sequence[str] | set[str] | None = None,
    *,
    precision_matrix: np.ndarray | None = None,
    cov_signals: Sequence[str] | None = None,
    covariance_matrix: np.ndarray | None = None,
    method: str | None = None,
) -> pd.DataFrame:
    """Compute per-component trailing anomaly scores (`method`: 'mahalanobis' or 'l2_legacy').

    By default uses the Ledoit-Wolf precision matrix Mahalanobis score with a chi-square
    threshold tied to `target_false_alarm_rate` and per-signal EWMA/CUSUM accumulators.
    Set `method='l2_legacy'` (or `profile['anomaly']['method'] = 'l2_legacy'`) for ablation.
    """
    residuals = mask_residuals(residuals, masked_signals)
    eff_method = (method or profile.get("anomaly", {}).get("method", "mahalanobis")).lower()
    if eff_method == "l2_legacy":
        return _score_l2_legacy(residuals, sigma, profile)
    return _score_mahalanobis(
        residuals,
        sigma,
        profile,
        precision_matrix=precision_matrix,
        cov_signals=cov_signals,
        covariance_matrix=covariance_matrix,
    )


def calibrate_arl(
    healthy_residuals: pd.DataFrame,
    sigma: Mapping[str, float],
    profile: Mapping[str, Any],
    *,
    precision_matrix: np.ndarray | None = None,
    cov_signals: Sequence[str] | None = None,
    covariance_matrix: np.ndarray | None = None,
    target_arl_min: float = 10000.0,
    far_grid: Sequence[float] = (3.0e-4, 1.0e-4, 3.0e-5, 1.0e-5),
    alpha_grid: Sequence[float] = (0.10, 0.15, 0.20),
    persist_grid: Sequence[int] = (4, 6, 8),
) -> dict[str, Any]:
    """Calibrate EWMA smoothing, chi-square FAR, and persistence against healthy ARL_0."""
    from copy import deepcopy

    n_steps = max(1, len(healthy_residuals))
    n_comps = max(1, len(profile.get("components", {})))
    total_trials = n_steps * n_comps
    candidates: list[dict[str, Any]] = []

    for far in far_grid:
        for alpha in alpha_grid:
            prof = deepcopy(dict(profile))
            prof.setdefault("anomaly", {})
            prof["anomaly"]["method"] = "mahalanobis"
            prof["anomaly"]["target_false_alarm_rate"] = float(far)
            prof["anomaly"]["ewma_alpha"] = float(alpha)
            sc_df = _score_mahalanobis(
                healthy_residuals,
                sigma,
                prof,
                precision_matrix=precision_matrix,
                cov_signals=cov_signals,
                covariance_matrix=covariance_matrix,
            )
            for persist in persist_grid:
                prof["anomaly"]["persist"] = int(persist)
                al_df = alerts(sc_df, prof)
                false_alarms = int(al_df.to_numpy().sum())
                far_emp = false_alarms / float(total_trials)
                arl_emp = (
                    float(total_trials) / float(false_alarms)
                    if false_alarms > 0
                    else float(total_trials)
                )
                candidates.append(
                    {
                        "target_false_alarm_rate": float(far),
                        "ewma_alpha": float(alpha),
                        "persist": int(persist),
                        "false_alarms": false_alarms,
                        "empirical_far": round(far_emp, 8),
                        "empirical_arl0": round(arl_emp, 1),
                        "meets_arl_target": false_alarms == 0 or arl_emp >= target_arl_min,
                    }
                )

    passing = [c for c in candidates if c["false_alarms"] == 0 and c["meets_arl_target"]]
    chosen = (
        min(passing, key=lambda c: (c["persist"], -c["ewma_alpha"], -c["target_false_alarm_rate"]))
        if passing
        else min(candidates, key=lambda c: (c["false_alarms"], c["persist"]))
    )
    return {"chosen": chosen, "candidates": candidates}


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
