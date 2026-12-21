"""Degradation index and causal trend extrapolation from past observations only."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd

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
) -> pd.DataFrame:
    """Compute per-component degradation index in [0..1+] using causal trailing windows.

    0 = expected behaviour, 1 = deviation has reached the stated functional limit.
    Supports optional `limit_direction` ('high' or 'low') per signal, defaulting to |r|.
    """
    out = pd.DataFrame(index=residuals.index)
    signals_cfg = profile["signals"]

    for comp, spec in profile["components"].items():
        parts: list[pd.Series] = []
        for s in spec.get("signals", []):
            if s not in residuals or s not in signals_cfg or "limit_delta" not in signals_cfg[s]:
                continue
            limit_delta = float(signals_cfg[s]["limit_delta"])
            direction = signals_cfg[s].get("limit_direction")
            if direction == "high":
                ratio = residuals[s].clip(lower=0.0) / limit_delta
            elif direction == "low":
                ratio = (-residuals[s]).clip(lower=0.0) / limit_delta
            else:
                ratio = residuals[s].abs() / limit_delta
            parts.append(ratio)

        if not parts:
            out[comp] = float("nan")
            continue

        worst = pd.concat(parts, axis=1).max(axis=1)
        out[comp] = worst.rolling(30, min_periods=10).median()

    return out


def forecast(
    index: pd.Series,
    profile: Mapping[str, Any],
    draws: int = 2000,
    seed: int = 0,
    forecaster: RULForecaster | None = None,
    use_pretrained: bool = True,
) -> dict[str, Any]:
    """Forecast RUL (hours + calibrated CQR range) and horizon risk from causal past trend."""
    cfg = profile["predict"]
    y_full = index.dropna()
    y = y_full.iloc[-int(cfg["window"]):]
    none_result: dict[str, Any] = {
        "status": "no_trend",
        "rul_h": None,
        "rul_p25_h": None,
        "rul_low_h": None,
        "rul_high_h": None,
        "risk_in_horizon": None,
        "rate_per_h": 0.0,
    }
    if len(y) < 60 or float(y.iloc[-1]) < float(cfg["min_index"]):
        return none_result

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
        return none_result

    active_fc = forecaster
    if (
        active_fc is None
        and use_pretrained
        and profile.get("asset_id") == "centrifugal_pump_01"
    ):
        active_fc = get_default_forecaster()

    if active_fc is not None and active_fc.is_fitted:
        comp_name = str(index.name) if index.name else None
        pred = active_fc.predict(
            y_full.values,
            sample_seconds=float(profile["sample_seconds"]),
            component=comp_name,
        )
        return {
            "status": "degrading",
            "rul_h": pred["rul_h"],
            "rul_p25_h": pred.get("rul_p25_h", round(0.65 * pred["rul_h"] + 0.35 * pred["rul_low_h"], 4)),
            "rul_low_h": pred["rul_low_h"],
            "rul_high_h": pred["rul_high_h"],
            "risk_in_horizon": pred["risk_in_horizon"],
            "rate_per_h": float(slope),
        }

    rul = estimate_rul(now, slope, lo, hi, limit=1.0)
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
        "rul_h": rul["rul_h"],
        "rul_p25_h": p25_fallback,
        "rul_low_h": rul["rul_low_h"],
        "rul_high_h": rul["rul_high_h"],
        "risk_in_horizon": risk,
        "rate_per_h": float(slope),
    }
