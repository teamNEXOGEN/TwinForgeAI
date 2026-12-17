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
    clean = df.copy()
    signals = profile["signals"]
    flags = pd.DataFrame(FLAG_OK, index=df.index, columns=list(signals))
    n = max(2, int(profile["anomaly"]["stuck_count"]))

    for name, spec in signals.items():
        if name not in clean:
            clean[name] = float("nan")

        x = pd.to_numeric(clean[name], errors="coerce")
        flags.loc[x.isna(), name] = FLAG_MISSING

        low, high = float(spec["min"]), float(spec["max"])
        flags.loc[(x < low) | (x > high), name] = FLAG_OUT_OF_RANGE

        # Apply stuck-value check only to analogue signals (Blueprint Section 8 Phase 4).
        is_digital = bool(spec.get("digital", False)) or spec.get("type") == "digital"
        if not is_digital:
            roll_max = x.rolling(n, min_periods=n).max()
            roll_min = x.rolling(n, min_periods=n).min()
            stuck = x.notna() & (roll_max == roll_min)
            flags.loc[stuck, name] = FLAG_STUCK

        clean[name] = x.where(flags[name] == FLAG_OK)

    return clean, flags


__all__ = ["align", "validate"]
