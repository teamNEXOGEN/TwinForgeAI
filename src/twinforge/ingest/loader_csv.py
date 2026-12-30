"""CSV loaders for single-stream telemetry, multi-rate streams, and maintenance logs."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from .schema import assert_not_truth_path, normalize_telemetry_frame


def load_telemetry_csv(
    path: str | Path,
    profile: Mapping[str, Any] | None = None,
    column_map: Mapping[str, str] | None = None,
    source_units: Mapping[str, str] | None = None,
    timestamp_col: str = "timestamp",
    **read_csv_kwargs: Any,
) -> pd.DataFrame:
    """Load a telemetry CSV file and normalize timestamps, columns, and units.

    Refuses to load files from ground-truth directories (PS 4.5).
    """
    csv_path = assert_not_truth_path(path)
    raw = pd.read_csv(csv_path, **read_csv_kwargs)
    return normalize_telemetry_frame(
        raw,
        profile=profile,
        column_map=column_map,
        source_units=source_units,
        timestamp_col=timestamp_col,
    )


def load_multi_stream_csvs(
    stream_specs: Sequence[Mapping[str, Any]],
    profile: Mapping[str, Any] | None = None,
) -> list[pd.DataFrame]:
    """Load multiple CSV telemetry streams into normalized frames for `preprocess.align()`."""
    frames: list[pd.DataFrame] = []
    for spec in stream_specs:
        frame = load_telemetry_csv(
            path=spec["path"],
            profile=profile,
            column_map=spec.get("column_map"),
            source_units=spec.get("source_units"),
            timestamp_col=spec.get("timestamp_col", "timestamp"),
        )
        frames.append(frame)
    return frames


def load_maintenance_csv(
    path: str | Path,
    ts_col: str = "ts",
    component_col: str = "component",
    work_col: str = "work",
) -> list[dict[str, str]]:
    """Load maintenance history CSV as chronologically sorted record dictionaries."""
    csv_path = assert_not_truth_path(path)
    df = pd.read_csv(csv_path)
    required = {ts_col, component_col, work_col}
    missing = sorted(required - set(df.columns))
    if missing:
        raise ValueError(f"Maintenance CSV missing required columns: {missing}")

    ts_parsed = pd.to_datetime(df[ts_col], errors="coerce", utc=True).dt.tz_localize(None)
    cleaned = df.assign(_ts=ts_parsed).dropna(subset=["_ts"]).sort_values("_ts")

    records: list[dict[str, str]] = []
    for _, row in cleaned.iterrows():
        records.append(
            {
                "ts": row["_ts"].isoformat(),
                "component": str(row[component_col]).strip(),
                "work": str(row[work_col]).strip(),
            }
        )
    return records
