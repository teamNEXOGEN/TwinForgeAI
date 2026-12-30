"""Causal validation: flag missing, out-of-range, and stuck values without future leakage."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pandas as pd

from .align import align
from .quality_flags import FLAG_MISSING, FLAG_OK, FLAG_OUT_OF_RANGE, FLAG_STUCK


def validate(
    df: pd.DataFrame,
    profile: Mapping[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (clean values with NaN for bad samples, table of quality flags)."""
    import numpy as np

    clean = df.copy()
    signals = profile["signals"]
    n = max(2, int(profile["anomaly"]["stuck_count"]))
    n_rows = len(df)
    flags_cols: dict[str, np.ndarray] = {}

    for name, spec in signals.items():
        if name not in clean:
            clean[name] = float("nan")
            flags_cols[name] = np.full(n_rows, FLAG_MISSING, dtype=object)
            continue

        x = pd.to_numeric(clean[name], errors="coerce")
        x_arr = x.to_numpy(dtype=float)
        low, high = float(spec["min"]), float(spec["max"])
        is_na = np.isnan(x_arr)
        is_oor = (~is_na) & ((x_arr < low) | (x_arr > high))

        # Apply stuck-value check only to analogue signals (Blueprint Section 8 Phase 4).
        is_digital = bool(spec.get("digital", False)) or spec.get("type") == "digital"
        if not is_digital and n_rows >= n:
            roll_max = x.rolling(n, min_periods=n).max().to_numpy(dtype=float)
            roll_min = x.rolling(n, min_periods=n).min().to_numpy(dtype=float)
            is_stuck = (~is_na) & (roll_max == roll_min)
        else:
            is_stuck = np.zeros(n_rows, dtype=bool)

        col_flags = np.full(n_rows, FLAG_OK, dtype=object)
        if is_na.any():
            col_flags[is_na] = FLAG_MISSING
        if is_oor.any():
            col_flags[is_oor] = FLAG_OUT_OF_RANGE
        if is_stuck.any():
            col_flags[is_stuck] = FLAG_STUCK
        flags_cols[name] = col_flags

        clean_arr = x_arr.copy()
        clean_arr[is_na | is_oor | is_stuck] = np.nan
        clean[name] = clean_arr

    flags = pd.DataFrame(flags_cols, index=df.index)
    return clean, flags


__all__ = ["align", "validate"]
