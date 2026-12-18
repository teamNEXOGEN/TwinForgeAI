"""Causal backward-only time-grid alignment for multi-rate telemetry streams."""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd


def align(
    streams: Sequence[pd.DataFrame],
    freq: str = "60s",
    tolerance: str = "90s",
) -> pd.DataFrame:
    """Join streams that tick at different times onto one grid, looking backward only."""
    valid_streams = [s for s in streams if len(s) > 0]
    if not valid_streams:
        return pd.DataFrame(columns=["timestamp"])

    prepared: list[pd.DataFrame] = []
    for stream in valid_streams:
        s = stream.copy()
        s["timestamp"] = pd.to_datetime(s["timestamp"])
        s = s.sort_values("timestamp").drop_duplicates("timestamp", keep="last")
        prepared.append(s)

    start = min(s["timestamp"].iloc[0] for s in prepared).ceil(freq)
    end = max(s["timestamp"].iloc[-1] for s in prepared)
    if start > end:
        start = min(s["timestamp"].iloc[0] for s in prepared)

    grid = pd.DataFrame({"timestamp": pd.date_range(start, end, freq=freq)})
    tol = pd.Timedelta(tolerance)

    for s in prepared:
        overlap = [c for c in s.columns if c != "timestamp" and c in grid.columns]
        if overlap:
            s = s.drop(columns=overlap)
        grid = pd.merge_asof(
            grid,
            s,
            on="timestamp",
            direction="backward",
            tolerance=tol,
        )

    return grid
