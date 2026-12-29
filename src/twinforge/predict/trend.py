"""Degradation index and causal trend extrapolation from past observations only."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from ..anomaly.detector import mask_residuals
from .envelope import (
    DEFAULT_TRAINING_ENVELOPE,
    DEFAULT_WIDENING_RULE,
    compute_index_roughness_and_reversals,
    compute_out_of_envelope_score,
    widening_multiplier,
)
from .forecaster import RULForecaster
from .risk import failure_risk_in_horizon
from .rul import estimate_rul, fit_theilsen_trend
from .state_space import KalmanDegradationFilter

_DEFAULT_MODELS_DIR = Path(__file__).resolve().parents[3] / "models"
_CACHED_FORECASTER: dict[str, RULForecaster | None] = {}


def get_default_forecaster(models_dir: Path | None = None) -> RULForecaster | None:
    """Lazily load and cache the trained CQR RULForecaster from `models/`."""
    target = str((models_dir or _DEFAULT_MODELS_DIR).resolve())
    if target not in _CACHED_FORECASTER:
        _CACHED_FORECASTER[target] = RULForecaster.load(target)
    return _CACHED_FORECASTER[target]


def clear_forecaster_cache() -> None:
    """Clear cached forecaster (used after retraining)."""
    _CACHED_FORECASTER.clear()


def degradation_index(
    residuals: pd.DataFrame,
    profile: Mapping[str, Any],
    masked_signals: Sequence[str] | set[str] | None = None,
) -> pd.DataFrame:
    """Compute per-component degradation index in [0..1+] using causal trailing windows.

    0 = expected behaviour, 1 = deviation has reached the stated functional limit.
    Supports optional `limit_direction` ('high' or 'low') per signal, defaulting to |r|.
    Faulty signals supplied via `masked_signals` are masked to NaN before aggregation.
    """
    import numpy as np

    residuals = mask_residuals(residuals, masked_signals)
    if residuals.empty:
        return pd.DataFrame(index=residuals.index, columns=list(profile["components"].keys()), dtype=float)

    signals_cfg = profile["signals"]
    ratios: dict[str, np.ndarray] = {}
    for sig, spec in signals_cfg.items():
        if sig not in residuals or not isinstance(spec, Mapping) or "limit_delta" not in spec:
            continue
        arr = residuals[sig].to_numpy(dtype=float)
        limit_delta = float(spec["limit_delta"])
        direction = spec.get("limit_direction")
        if direction == "high":
            ratios[sig] = np.clip(arr, 0.0, None) / limit_delta
        elif direction == "low":
            ratios[sig] = np.clip(-arr, 0.0, None) / limit_delta
        else:
            ratios[sig] = np.abs(arr) / limit_delta

    worst_cols: dict[str, np.ndarray] = {}
    nan_comps: list[str] = []
    for comp, spec in profile["components"].items():
        parts = [ratios[s] for s in spec.get("signals", []) if s in ratios]
        if not parts:
            nan_comps.append(comp)
            continue
        stacked = np.vstack(parts)
        all_nan = np.all(np.isnan(stacked), axis=0)
        stacked_safe = np.where(np.isnan(stacked), -np.inf, stacked)
        worst_arr = np.max(stacked_safe, axis=0)
        worst_arr[all_nan] = np.nan
        worst_cols[comp] = worst_arr

    out = pd.DataFrame(worst_cols, index=residuals.index).rolling(30, min_periods=10).median()
    for comp in nan_comps:
        out[comp] = float("nan")
    return out[list(profile["components"].keys())]


def forecast(
    index: pd.Series,
    profile: Mapping[str, Any],
    draws: int = 2000,
    seed: int = 0,
    forecaster: RULForecaster | None = None,
    use_pretrained: bool = True,
    context_info: Mapping[str, Any] | None = None,
    apply_envelope_guard: bool = True,
) -> dict[str, Any]:
    """Forecast RUL (hours + calibrated CQR range) and horizon risk from causal past trend.

    Returns ``None`` RUL fields with ``reason`` equal to ``'healthy'`` or ``'no_trend'``
    whenever no positive degradation trend exists, ``'not_reliable'`` when severely out of
    envelope, and ``rul_display_mode`` ``'lower_bound'`` / ``'trend'`` beyond training range.
    """
    cfg = profile["predict"]
    min_index = float(cfg["min_index"])
    min_samples = int(cfg.get("min_trend_samples", 60))
    y_full = index.dropna()
    y = y_full.iloc[-int(cfg["window"]):]

    active_fc = forecaster
    if (
        active_fc is None
        and use_pretrained
        and profile.get("asset_id") == "centrifugal_pump_01"
    ):
        active_fc = get_default_forecaster()

    prior_rul = (
        getattr(active_fc, "prior_rul_h", None)
        if active_fc is not None and active_fc.is_fitted
        else None
    )

    def _no_rul(reason: str, risk: float | None = None) -> dict[str, Any]:
        out: dict[str, Any] = {
            "status": "no_trend",
            "reason": reason,
            "rul_display_mode": "no_trend",
            "rul_reliable": True,
            "rul_h": None,
            "rul_p20_h": None,
            "rul_p25_h": None,
            "rul_low_h": None,
            "rul_high_h": None,
            "risk_in_horizon": risk,
            "rate_per_h": 0.0,
            "out_of_envelope_score": 0.0,
            "widening_factor": 1.0,
        }
        if prior_rul is not None:
            out["prior_rul"] = prior_rul
        return out

    if len(y) == 0 or float(y.iloc[-1]) < min_index:
        return _no_rul("healthy")
    if len(y) < min_samples:
        return _no_rul("no_trend")

    trend = fit_theilsen_trend(
        y.values,
        sample_seconds=float(profile["sample_seconds"]),
        confidence=0.90,
    )
    slope = trend["slope"]
    lo = trend["slope_low"]
    hi = trend["slope_high"]
    now = float(y.iloc[-1])
    if slope <= 0.0 or (lo <= 0.0 and now < 0.25):
        return _no_rul("healthy" if now < min_index else "no_trend")

    if active_fc is not None and active_fc.is_fitted:
        comp_name = str(index.name) if index.name else None
        pred = active_fc.predict(
            y_full.values,
            sample_seconds=float(profile["sample_seconds"]),
            component=comp_name,
            min_index=min_index,
            min_samples=min_samples,
            context_info=dict(context_info) if context_info is not None else None,
            apply_envelope_guard=apply_envelope_guard,
        )
        if pred.get("status") != "degrading":
            return _no_rul(str(pred.get("reason") or "no_trend"), risk=pred.get("risk_in_horizon"))
        dmode = str(pred.get("rul_display_mode") or ("point" if pred.get("rul_h") is not None else "withheld"))
        if pred.get("rul_h") is None:
            out_nonpoint: dict[str, Any] = {
                "status": "degrading",
                "reason": str(pred.get("reason") or "not_reliable"),
                "rul_display_mode": dmode,
                "rul_reliable": bool(pred.get("rul_reliable", dmode != "withheld")),
                "rul_h": None,
                "rul_p20_h": None,
                "rul_p25_h": None,
                "rul_low_h": pred.get("rul_low_h"),
                "rul_high_h": pred.get("rul_high_h"),
                "risk_in_horizon": pred.get("risk_in_horizon"),
                "rate_per_h": float(pred.get("rate_per_h") if pred.get("rate_per_h") is not None else slope),
                "out_of_envelope_score": float(pred.get("out_of_envelope_score", 0.0)),
                "envelope_breakdown": pred.get("envelope_breakdown"),
                "widening_factor": float(pred.get("widening_factor", 1.0)),
            }
            if pred.get("prior_rul") is not None:
                out_nonpoint["prior_rul"] = pred["prior_rul"]
            return out_nonpoint

        rul_p50 = float(pred["rul_h"])
        rul_lo = float(pred["rul_low_h"])
        rul_p20 = float(pred.get("rul_p20_h") if pred.get("rul_p20_h") is not None else (0.72 * rul_p50 + 0.28 * rul_lo))
        rul_p25 = float(pred.get("rul_p25_h") if pred.get("rul_p25_h") is not None else max(rul_p20, 0.78 * rul_p50 + 0.22 * rul_lo))
        out = {
            "status": "degrading",
            "reason": str(pred.get("reason") or "degrading"),
            "rul_display_mode": dmode,
            "rul_reliable": bool(pred.get("rul_reliable", True)),
            "rul_h": rul_p50,
            "rul_p20_h": round(min(rul_p20, rul_p50), 4),
            "rul_p25_h": round(min(max(rul_p20, rul_p25), rul_p50), 4),
            "rul_low_h": round(min(rul_lo, rul_p20), 4),
            "rul_high_h": pred["rul_high_h"],
            "risk_in_horizon": pred["risk_in_horizon"],
            "rate_per_h": float(slope),
            "out_of_envelope_score": float(pred.get("out_of_envelope_score", 0.0)),
            "envelope_breakdown": pred.get("envelope_breakdown"),
            "widening_factor": float(pred.get("widening_factor", 1.0)),
        }
        if pred.get("prior_rul") is not None:
            out["prior_rul"] = pred["prior_rul"]
        return out

    rul = estimate_rul(now, slope, lo, hi, limit=1.0, min_index=min_index)
    if rul["rul_h"] is None:
        return _no_rul(str(rul.get("reason") or "no_trend"))

    kf_pred = KalmanDegradationFilter().predict_rul(
        y_full.values,
        sample_seconds=float(profile["sample_seconds"]),
        horizon_h=float(cfg["horizon_h"]),
        min_index=min_index,
        min_samples=min_samples,
        draws=500,
        seed=seed,
    )
    rul_ts = float(rul["rul_h"])
    rul_lo_ts = float(rul["rul_low_h"])
    rul_hi_ts = float(rul["rul_high_h"])
    if kf_pred.get("rul_h") is not None:
        rul_h_val = 0.70 * rul_ts + 0.30 * float(kf_pred["rul_h"])
        rul_p20_val = 0.70 * (0.72 * rul_ts + 0.28 * rul_lo_ts) + 0.30 * float(kf_pred["rul_p20_h"])
        rul_low_val = min(rul_lo_ts, float(kf_pred["rul_low_h"]), rul_p20_val)
        rul_high_val = max(rul_hi_ts, float(kf_pred["rul_high_h"]), rul_h_val)
    else:
        rul_h_val = rul_ts
        rul_p20_val = 0.72 * rul_ts + 0.28 * rul_lo_ts
        rul_low_val = min(rul_lo_ts, rul_p20_val)
        rul_high_val = max(rul_hi_ts, rul_h_val)

    risk = failure_risk_in_horizon(
        now,
        slope=slope,
        slope_low=lo,
        slope_high=hi,
        horizon_h=float(cfg["horizon_h"]),
        limit=1.0,
        draws=draws,
        seed=seed,
    )

    p20_fallback = round(min(rul_p20_val, rul_h_val), 4)
    p25_fallback = round(min(max(p20_fallback, 0.65 * rul_h_val + 0.35 * rul_low_val), rul_h_val), 4)
    ctx = dict(context_info or {})
    rough = compute_index_roughness_and_reversals(y_full.values, sample_seconds=float(profile["sample_seconds"]))
    env_fb = compute_out_of_envelope_score(
        load_values=ctx.get("load_values"),
        ambient_values=ctx.get("ambient_values"),
        signal_noise=ctx.get("signal_noise"),
        missing_signal_frac=float(ctx.get("missing_signal_frac", 0.0) or 0.0),
        index_series=y_full.values,
        resid_std=rough["resid_std"],
        reversal_fraction=rough["reversal_fraction"],
        rate_per_h=slope,
        kf_rate_std=float(kf_pred.get("rate_std_per_h", 0.0) or 0.0),
        horizon_est_h=rul_h_val,
        sample_seconds=float(profile["sample_seconds"]),
        training_envelope=DEFAULT_TRAINING_ENVELOPE,
        calibrated_load_range=ctx.get("calibrated_load_range"),
        calibrated_ambient_range=ctx.get("calibrated_ambient_range"),
    )
    widen_fb = widening_multiplier(env_fb["score"], DEFAULT_WIDENING_RULE) if apply_envelope_guard else 1.0
    low_adj = max(0.0, rul_h_val - widen_fb * max(0.0, rul_h_val - rul_low_val))
    high_adj = max(rul_h_val, rul_h_val + widen_fb * max(0.0, rul_high_val - rul_h_val))
    return {
        "status": "degrading",
        "reason": "degrading",
        "rul_display_mode": "point",
        "rul_reliable": True,
        "rul_h": round(rul_h_val, 4),
        "rul_p20_h": min(p20_fallback, round(rul_h_val, 4)),
        "rul_p25_h": min(p25_fallback, round(rul_h_val, 4)),
        "rul_low_h": round(min(low_adj, p20_fallback), 4),
        "rul_high_h": round(high_adj, 4),
        "risk_in_horizon": risk,
        "rate_per_h": float(slope),
        "out_of_envelope_score": float(env_fb["score"]),
        "envelope_breakdown": env_fb,
        "widening_factor": round(float(widen_fb), 3),
    }
