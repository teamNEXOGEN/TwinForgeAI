"""Signal quality flag constants and per-component quality aggregation."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import pandas as pd


FLAG_OK = "ok"
FLAG_MISSING = "missing"
FLAG_OUT_OF_RANGE = "out_of_range"
FLAG_STUCK = "stuck"

QUALITY_OK = "ok"
QUALITY_REDUCED = "reduced"
QUALITY_UNKNOWN = "unknown"


def component_quality_status(
    flags_row: Mapping[str, str],
    component_signals: Sequence[str],
    context_signals: Sequence[str],
) -> str:
    """Determine component data quality ('ok', 'reduced', or 'unknown').

    Matches Blueprint Section 10.9: if no component health signal is usable or any
    required context signal is bad, return 'unknown' (never treat missing as healthy).
    """
    usable = any(flags_row.get(s) == FLAG_OK for s in component_signals)
    context_ok = all(flags_row.get(s) == FLAG_OK for s in context_signals)
    if not (usable and context_ok):
        return QUALITY_UNKNOWN

    bad = sum(
        flags_row.get(s) != FLAG_OK
        for s in list(component_signals) + list(context_signals)
    )
    return QUALITY_REDUCED if bad else QUALITY_OK


def summarize_quality_flags(flags: pd.DataFrame) -> dict[str, Any]:
    """Summarize counts of quality flags per signal and overall usable ratio."""
    total_cells = int(flags.size)
    if total_cells == 0:
        return {"total_samples": 0, "ok_ratio": None, "per_signal": {}}

    per_signal: dict[str, dict[str, int]] = {}
    for col in flags.columns:
        series = flags[col]
        per_signal[str(col)] = {
            FLAG_OK: int((series == FLAG_OK).sum()),
            FLAG_MISSING: int((series == FLAG_MISSING).sum()),
            FLAG_OUT_OF_RANGE: int((series == FLAG_OUT_OF_RANGE).sum()),
            FLAG_STUCK: int((series == FLAG_STUCK).sum()),
        }

    ok_cells = int((flags == FLAG_OK).sum().sum())
    return {
        "total_samples": int(len(flags)),
        "ok_ratio": float(ok_cells / total_cells),
        "per_signal": per_signal,
    }
