"""Residual computation and healthy spread estimation helpers."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd


def compute_residuals(
    measured: pd.DataFrame,
    expected: pd.DataFrame,
    signals: Sequence[str] | None = None,
) -> pd.DataFrame:
    """Compute residual = measured - expected across health signals."""
    cols = list(signals) if signals is not None else [c for c in expected.columns if c in measured.columns]
    return measured[cols] - expected[cols]


def estimate_residual_sigma(
    residuals: pd.DataFrame,
    min_sigma: float = 1e-6,
) -> dict[str, float]:
    """Estimate per-signal healthy residual standard deviation floored at `min_sigma`."""
    sigma: dict[str, float] = {}
    for col in residuals.columns:
        series = pd.to_numeric(residuals[col], errors="coerce").dropna()
        std_val = float(series.std()) if len(series) > 1 else min_sigma
        if np.isnan(std_val):
            std_val = min_sigma
        sigma[str(col)] = max(std_val, float(min_sigma))
    return sigma


def standardized_residuals(
    residuals: pd.DataFrame,
    sigma: Mapping[str, float],
) -> pd.DataFrame:
    """Scale residuals by per-signal healthy standard deviation."""
    cols = [c for c in residuals.columns if c in sigma]
    denom = pd.Series({c: max(float(sigma[c]), 1e-6) for c in cols}, dtype=float)
    return residuals[cols] / denom
