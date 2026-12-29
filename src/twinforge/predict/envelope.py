"""Out-of-envelope scoring, validation-fitted interval widening, and long-horizon RUL modes."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import math
from typing import Any

import numpy as np


DEFAULT_TRAINING_ENVELOPE: dict[str, Any] = {
    "load_range": [0.35, 1.25],
    "ambient_range": [16.0, 40.0],
    "train_max_horizon_h": 38.0,
    "train_index_noise_ref": 0.0075,
    "train_signal_sigma_ref": {},
}

DEFAULT_WIDENING_RULE: dict[str, Any] = {
    "tau": 0.18,
    "slope": 1.65,
    "quad": 1.15,
    "max_widen": 4.5,
    "unreliable_threshold": 1.65,
    "trend_only_noise_threshold": 1.35,
    "fitted_on": "default_prior",
    "val_bins": [],
}


def compute_signal_noise_stats(
    residuals: Any,
    signals: Sequence[str],
    flags: Any | None = None,
) -> tuple[dict[str, float], float]:
    """Causally estimate short-scale MAD noise std per signal and missing fraction."""
    noise_out: dict[str, float] = {}
    missing_count = 0
    total = max(1, len(signals))

    for sig in signals:
        is_bad = False
        if flags is not None and sig in getattr(flags, "columns", ()):
            tail_f = flags[sig].iloc[-min(len(flags), 30) :]
            bad_frac = float((tail_f != "ok").mean()) if len(tail_f) else 1.0
            if bad_frac >= 0.85:
                is_bad = True
        if not is_bad and sig in getattr(residuals, "columns", ()):
            arr = np.asarray(residuals[sig].iloc[-min(len(residuals), 60) :], dtype=float)
            finite = arr[np.isfinite(arr)]
            if len(finite) >= 6:
                d1 = np.diff(finite)
                mad = float(np.median(np.abs(d1 - np.median(d1))))
                short_std = (mad * 1.4826) / math.sqrt(2.0)
                if short_std <= 1e-9:
                    short_std = float(np.std(d1) / math.sqrt(2.0))
                noise_out[str(sig)] = float(max(short_std, 1e-6))
            elif len(finite) == 0:
                is_bad = True
        elif sig not in getattr(residuals, "columns", ()):
            is_bad = True

        if is_bad:
            missing_count += 1

    return noise_out, float(missing_count / total)


def compute_index_roughness_and_reversals(
    y_series: Sequence[float] | np.ndarray,
    sample_seconds: float = 60.0,
) -> dict[str, float]:
    """Measure local index noise roughness and non-monotonic negative reversals."""
    arr = np.asarray(y_series, dtype=float)
    arr = arr[np.isfinite(arr)]
    if len(arr) < 6:
        return {"resid_std": 0.0, "short_noise": 0.0, "reversal_fraction": 0.0}

    sp_h = 3600.0 / max(float(sample_seconds), 1.0)
    w4 = max(6, int(round(4.0 * sp_h)))
    w8 = max(w4, int(round(8.0 * sp_h)))
    tail4 = arr[-min(len(arr), w4) :]
    tail8 = arr[-min(len(arr), w8) :]

    # Detrended residual std over trailing 4h window
    x = np.arange(len(tail4), dtype=float) / sp_h
    xm = float(x.mean())
    ym = float(tail4.mean())
    dx = x - xm
    denom = float(np.dot(dx, dx))
    slope = float(np.dot(dx, tail4 - ym) / denom) if denom > 1e-12 else 0.0
    intercept = ym - slope * xm
    resid_std = float(np.std(tail4 - (intercept + slope * x)))

    # First-difference MAD noise scale
    d1 = np.diff(tail4)
    if len(d1):
        mad = float(np.median(np.abs(d1 - np.median(d1))))
        short_noise = float(max((mad * 1.4826) / math.sqrt(2.0), 0.0))
    else:
        short_noise = 0.0

    # Non-monotonic drop/reversal ratio over trailing 8h smoothed trajectory
    # Catches severe oscillatory bursts (e.g. +0.48 then -0.50 on industrial bearings)
    # without firing on tiny sensor jitter.
    step_pts = max(1, int(round(0.5 * sp_h)))
    sampled = tail8[::step_pts]
    if sampled[-1] != tail8[-1]:
        sampled = np.append(sampled, tail8[-1])
    if len(sampled) >= 3:
        diffs = np.diff(sampled)
        pos_gain = float(np.sum(np.clip(diffs, 0.0, None)))
        neg_drop = float(np.sum(np.clip(-diffs, 0.0, None)))
        total_var = pos_gain + neg_drop
        max_drop = float(np.max(np.maximum.accumulate(sampled) - sampled))
        reversal_frac = float(
            min(
                1.0,
                0.5 * (neg_drop / max(total_var, 0.12)) + 0.5 * max(0.0, (max_drop - 0.08) / 0.25),
            )
        )
    else:
        reversal_frac = 0.0

    return {
        "resid_std": resid_std,
        "short_noise": short_noise,
        "reversal_fraction": reversal_frac,
    }


def _range_excursion_score(
    values: Sequence[float] | np.ndarray | float | None,
    bounds: Sequence[float] | tuple[float, float] | None,
    *,
    min_half_span: float,
    nan_weight: float = 1.5,
) -> float:
    if values is None or not bounds or len(bounds) < 2:
        return 0.0
    lo, hi = float(bounds[0]), float(bounds[1])
    if hi < lo:
        lo, hi = hi, lo
    half_span = max(float(min_half_span), 0.5 * (hi - lo))
    arr = np.atleast_1d(np.asarray(values, dtype=float))
    if len(arr) == 0:
        return 0.0
    finite = arr[np.isfinite(arr)]
    nan_frac = float(1.0 - (len(finite) / max(1, len(arr))))
    if len(finite) == 0:
        return float(nan_weight)
    exc = np.maximum(0.0, np.maximum(lo - finite, finite - hi)) / half_span
    # Combine typical (90th percentile) and peak excursion
    exc_stat = 0.7 * float(np.quantile(exc, 0.90)) + 0.3 * float(np.max(exc))
    return float(max(0.0, exc_stat + nan_weight * nan_frac))


def compute_out_of_envelope_score(
    *,
    load_values: Sequence[float] | np.ndarray | float | None = None,
    ambient_values: Sequence[float] | np.ndarray | float | None = None,
    signal_noise: Mapping[str, float] | None = None,
    missing_signal_frac: float = 0.0,
    index_series: Sequence[float] | np.ndarray | None = None,
    resid_std: float | None = None,
    reversal_fraction: float | None = None,
    rate_per_h: float | None = None,
    kf_rate_std: float | None = None,
    horizon_est_h: float | None = None,
    sample_seconds: float = 60.0,
    training_envelope: Mapping[str, Any] | None = None,
    calibrated_load_range: Sequence[float] | None = None,
    calibrated_ambient_range: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Compute interpretable 4-axis out-of-envelope score: load, ambient, residual noise, horizon."""
    env = {**DEFAULT_TRAINING_ENVELOPE, **(dict(training_envelope or {}))}
    train_load_rng = env.get("load_range") or DEFAULT_TRAINING_ENVELOPE["load_range"]
    train_amb_rng = env.get("ambient_range") or DEFAULT_TRAINING_ENVELOPE["ambient_range"]
    train_max_h = float(env.get("train_max_horizon_h") or DEFAULT_TRAINING_ENVELOPE["train_max_horizon_h"])
    idx_noise_ref = max(float(env.get("train_index_noise_ref") or 0.0075), 1e-4)
    sig_ref = env.get("train_signal_sigma_ref") or {}

    load_score = _range_excursion_score(load_values, train_load_rng, min_half_span=0.25, nan_weight=1.5)
    if calibrated_load_range and len(calibrated_load_range) >= 2:
        cal_l = _range_excursion_score(load_values, calibrated_load_range, min_half_span=0.25, nan_weight=0.0)
        load_score = float(max(load_score, 0.75 * cal_l + 0.5 * load_score))

    ambient_score = _range_excursion_score(ambient_values, train_amb_rng, min_half_span=6.0, nan_weight=0.8)
    if calibrated_ambient_range and len(calibrated_ambient_range) >= 2:
        cal_a = _range_excursion_score(ambient_values, calibrated_ambient_range, min_half_span=6.0, nan_weight=0.0)
        ambient_score = float(max(ambient_score, 0.75 * cal_a + 0.5 * ambient_score))

    # Residual noise / roughness / rate uncertainty
    sig_ratio = 1.0
    if signal_noise and sig_ref:
        ratios = [
            float(signal_noise[s]) / max(float(sig_ref[s]), 1e-6)
            for s in sig_ref
            if s in signal_noise and signal_noise[s] is not None and math.isfinite(float(signal_noise[s]))
        ]
        if ratios:
            sig_ratio = float(np.quantile(ratios, 0.75))

    if index_series is not None and (resid_std is None or reversal_fraction is None):
        rstats = compute_index_roughness_and_reversals(index_series, sample_seconds=sample_seconds)
        if resid_std is None:
            resid_std = rstats["resid_std"]
        if reversal_fraction is None:
            reversal_fraction = rstats["reversal_fraction"]

    idx_rstd = float(resid_std or 0.0)
    rev_frac = float(reversal_fraction or 0.0)
    idx_ratio = idx_rstd / idx_noise_ref

    rate_rel_std = 0.0
    if rate_per_h is not None and kf_rate_std is not None and abs(float(rate_per_h)) > 1e-5:
        rate_rel_std = float(kf_rate_std) / max(abs(float(rate_per_h)), 1e-4)

    sig_excess = max(0.0, sig_ratio - 1.20)
    idx_excess = max(0.0, idx_ratio - 1.45)
    rate_excess = max(0.0, rate_rel_std - 0.55)
    miss_frac = float(np.clip(missing_signal_frac, 0.0, 1.0))

    noise_score = float(
        0.55 * sig_excess
        + 0.45 * idx_excess
        + 0.90 * rev_frac
        + 0.25 * rate_excess
        + 0.30 * miss_frac
    )

    h_est = float(horizon_est_h) if horizon_est_h is not None and math.isfinite(float(horizon_est_h)) else None
    horizon_beyond_training = bool(h_est is not None and h_est > train_max_h * 1.05)
    if h_est is not None and h_est > train_max_h:
        horizon_score = float(min(2.0, (h_est - train_max_h) / max(12.0, 0.40 * train_max_h)))
    else:
        horizon_score = 0.0

    # Context+noise reliability score drives "RUL not reliable" gating (kept separate
    # from pure slow-horizon extrapolation so clean long-horizon assets emit lower bounds).
    reliability_score = float(
        math.sqrt(load_score**2 + ambient_score**2 + noise_score**2 + (0.25 * horizon_score) ** 2)
        + 0.20 * max(load_score, ambient_score, noise_score)
    )
    total_score = float(
        math.sqrt(load_score**2 + ambient_score**2 + noise_score**2 + horizon_score**2)
        + 0.20 * max(load_score, ambient_score, noise_score, horizon_score)
    )

    factors: list[str] = []
    if load_score >= 0.20:
        factors.append(f"load outside training range ({load_score:.2f})")
    if ambient_score >= 0.20:
        factors.append(f"ambient outside training range ({ambient_score:.2f})")
    if noise_score >= 0.20:
        details = []
        if sig_ratio > 1.25:
            details.append(f"{sig_ratio:.2f}x signal noise")
        if idx_ratio > 1.6:
            details.append(f"{idx_ratio:.1f}x index roughness")
        if rev_frac >= 0.25:
            details.append("non-monotonic reversals")
        if miss_frac >= 0.20:
            details.append(f"{int(round(miss_frac * 100))}% channels missing")
        factors.append(f"residual noise shift ({', '.join(details) if details else f'{noise_score:.2f}'})")
    if horizon_beyond_training and h_est is not None:
        factors.append(f"horizon ~{h_est:.1f}h > train max {train_max_h:.1f}h")

    return {
        "score": round(total_score, 4),
        "reliability_score": round(reliability_score, 4),
        "load_score": round(load_score, 4),
        "ambient_score": round(ambient_score, 4),
        "noise_score": round(noise_score, 4),
        "horizon_score": round(horizon_score, 4),
        "horizon_beyond_training": horizon_beyond_training,
        "horizon_est_h": round(h_est, 2) if h_est is not None else None,
        "train_max_horizon_h": round(train_max_h, 2),
        "sig_noise_ratio": round(sig_ratio, 3),
        "idx_noise_ratio": round(idx_ratio, 3),
        "reversal_fraction": round(rev_frac, 3),
        "factors": factors,
    }


def widening_multiplier(
    out_of_envelope_score: float,
    rule: Mapping[str, Any] | None = None,
) -> float:
    """Evaluate validation-fitted monotone widening multiplier >= 1.0."""
    r = {**DEFAULT_WIDENING_RULE, **(dict(rule or {}))}
    tau = float(r.get("tau", 0.18))
    slope = float(r.get("slope", 1.65))
    quad = float(r.get("quad", 1.15))
    max_widen = float(r.get("max_widen", 4.2))
    ex = max(0.0, float(out_of_envelope_score) - tau)
    factor = 1.0 + slope * ex + quad * (ex * ex)
    return float(min(max_widen, max(1.0, factor)))


def fit_validation_widening_rule(
    env_scores: Sequence[float] | np.ndarray,
    required_multipliers: Sequence[float] | np.ndarray,
    confidence: float = 0.92,
    rel_errors: Sequence[float] | np.ndarray | None = None,
    reliability_scores: Sequence[float] | np.ndarray | None = None,
) -> dict[str, Any]:
    """Fit monotone widening parameters strictly from validation nonconformity ratios.

    Given per-sample validation `env_scores` and `required_multipliers` (>= 1.0
    needed to cover true RUL from baseline CQR half-width), finds minimal monotone
    `1.0 + slope * max(0, s - tau) + quad * max(0, s - tau)^2` achieving target
    validation coverage within each elevated out-of-envelope stratum, plus the
    `unreliable_threshold` where relative validation error exceeds safe bounds.
    """
    scores = np.asarray(env_scores, dtype=float)
    reqs = np.maximum(1.0, np.asarray(required_multipliers, dtype=float))
    valid = np.isfinite(scores) & np.isfinite(reqs)
    scores = scores[valid]
    reqs = reqs[valid]

    if len(scores) < 15 or float(np.max(scores)) <= 0.25:
        return dict(DEFAULT_WIDENING_RULE)

    in_env_mask = scores <= 0.20
    tau = float(np.quantile(scores[in_env_mask], 0.90)) if int(np.sum(in_env_mask)) >= 10 else 0.18
    tau = float(np.clip(tau, 0.10, 0.30))

    edges = [tau, 0.45, 0.75, 1.10, 1.60, float("inf")]
    bin_stats: list[dict[str, Any]] = []
    target_xs: list[float] = []
    target_ys: list[float] = []
    for lo_b, hi_b in zip(edges[:-1], edges[1:]):
        mask = (scores > lo_b) & (scores <= hi_b)
        cnt = int(np.sum(mask))
        if cnt < 8:
            continue
        q_lvl = min(0.98, float(confidence) + 0.5 * (1.0 - float(confidence)))
        # Target multiplier smoothed between median-high and finite-sample conformal quantile
        mult_req = float(np.quantile(reqs[mask], min(0.96, confidence)))
        x_rep = float(np.median(scores[mask]))
        bin_stats.append({
            "bin": [round(lo_b, 3), round(hi_b, 3) if math.isfinite(hi_b) else None],
            "n": cnt,
            "median_env_score": round(x_rep, 4),
            "target_multiplier": round(mult_req, 4),
        })
        if x_rep > tau + 1e-3:
            target_xs.append(x_rep - tau)
            target_ys.append(max(0.0, mult_req - 1.0))

    slope = 1.4
    quad = 0.8
    if target_xs:
        best_err = float("inf")
        # Grid search conservative upper-envelope monotone quadratic fit
        for s_cand in np.linspace(0.6, 3.2, 27):
            for q_cand in np.linspace(0.0, 2.5, 26):
                preds = [s_cand * dx + q_cand * dx * dx for dx in target_xs]
                # Penalize under-covering validation strata heavily, excess width lightly
                under = sum(max(0.0, yt - yp) for yp, yt in zip(preds, target_ys))
                over = sum(max(0.0, yp - yt) for yp, yt in zip(preds, target_ys))
                loss = 6.0 * under + 0.35 * over
                if loss < best_err:
                    best_err = loss
                    slope = float(s_cand)
                    quad = float(q_cand)

    max_widen = float(max(3.8, min(6.0, max([b["target_multiplier"] for b in bin_stats], default=4.5) * 1.25)))

    # Select unreliable_threshold from validation reliability_scores where relative error
    # breaks down severely (if supplied), bounded to practical range [1.45, 2.20] so widening
    # handles moderate shifts before withholding.
    unrel_thr = float(DEFAULT_WIDENING_RULE["unreliable_threshold"])
    if rel_errors is not None and reliability_scores is not None:
        rerr = np.asarray(rel_errors, dtype=float)[valid]
        rrel = np.asarray(reliability_scores, dtype=float)[valid]
        high_grid = np.linspace(1.45, 2.20, 16)
        for thr in high_grid:
            m_above = rrel >= thr
            if int(np.sum(m_above)) >= 8 and float(np.median(rerr[m_above])) >= 1.20:
                unrel_thr = float(round(thr, 3))
                break

    return {
        "tau": round(tau, 4),
        "slope": round(slope, 4),
        "quad": round(quad, 4),
        "max_widen": round(max_widen, 3),
        "unreliable_threshold": round(unrel_thr, 3),
        "trend_only_noise_threshold": 1.35,
        "fitted_on": "validation",
        "val_samples": int(len(scores)),
        "val_bins": bin_stats,
    }
