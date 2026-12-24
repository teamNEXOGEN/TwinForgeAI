"""Degradation index and causal trend extrapolation from past observations only."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from ..anomaly.detector import mask_residuals
from .forecaster import RULForecaster
from .risk import failure_risk_in_horizon
from .rul import estimate_rul, fit_theilsen_trend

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
) -> dict[str, Any]:
    """Forecast RUL (hours + calibrated CQR range) and horizon risk from causal past trend.

    Returns ``None`` RUL fields with ``reason`` equal to ``'healthy'`` or ``'no_trend'``
    whenever no positive degradation trend exists.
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
            "rul_h": None,
            "rul_p25_h": None,
            "rul_low_h": None,
            "rul_high_h": None,
            "risk_in_horizon": risk,
            "rate_per_h": 0.0,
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
        )
        if pred.get("rul_h") is None:
            return _no_rul(str(pred.get("reason") or "no_trend"), risk=pred.get("risk_in_horizon"))
        out = {
            "status": "degrading",
            "reason": str(pred.get("reason") or "degrading"),
            "rul_h": pred["rul_h"],
            "rul_p25_h": pred.get("rul_p25_h", round(0.65 * pred["rul_h"] + 0.35 * pred["rul_low_h"], 4)),
            "rul_low_h": pred["rul_low_h"],
            "rul_high_h": pred["rul_high_h"],
            "risk_in_horizon": pred["risk_in_horizon"],
            "rate_per_h": float(slope),
        }
        if pred.get("prior_rul") is not None:
            out["prior_rul"] = pred["prior_rul"]
        return out

    rul = estimate_rul(now, slope, lo, hi, limit=1.0, min_index=min_index)
    if rul["rul_h"] is None:
        return _no_rul(str(rul.get("reason") or "no_trend"))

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

    p25_fallback = round(0.65 * float(rul["rul_h"]) + 0.35 * float(rul["rul_low_h"]), 4)
    return {
        "status": "degrading",
        "reason": "degrading",
        "rul_h": rul["rul_h"],
        "rul_p25_h": p25_fallback,
        "rul_low_h": rul["rul_low_h"],
        "rul_high_h": rul["rul_high_h"],
        "risk_in_horizon": risk,
        "rate_per_h": float(slope),
    }
