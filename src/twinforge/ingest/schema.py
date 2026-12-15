"""Telemetry schema validation, unit conversion, timestamp normalization, and leakage guards."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd


# Ground-truth columns that must never enter the ingestion/prediction pipeline (PS 4.5).
TRUTH_COLUMNS: frozenset[str] = frozenset(
    {
        "damage",
        "fault",
        "failed",
        "failure_time",
        "time_to_failure",
        "rul",
        "true_rul",
    }
)

PUMP_SIGNAL_UNITS: dict[str, str] = {
    "vibration": "mm/s",
    "bearing_temp": "degC",
    "motor_temp": "degC",
    "suction_pressure": "bar",
    "discharge_pressure": "bar",
    "flow_rate": "m3/h",
    "rpm": "rev/min",
    "motor_current": "A",
    "seal_leakage": "mL/min",
    "load": "pu",
    "ambient_temp": "degC",
}

DEMO_SIGNAL_UNITS: dict[str, str] = {
    "load": "pu",
    "ambient": "degC",
    "a_temp": "degC",
    "a_vib": "mm/s",
    "b_pressure": "bar",
    "b_temp": "degC",
}

_UNIT_CONVERTERS: dict[tuple[str, str], Callable[[pd.Series], pd.Series]] = {
    ("degF", "degC"): lambda s: (s - 32.0) * (5.0 / 9.0),
    ("K", "degC"): lambda s: s - 273.15,
    ("psi", "bar"): lambda s: s * 0.06894757,
    ("kPa", "bar"): lambda s: s * 0.01,
    ("MPa", "bar"): lambda s: s * 10.0,
    ("Pa", "bar"): lambda s: s * 1e-5,
    ("m/s", "mm/s"): lambda s: s * 1000.0,
    ("in/s", "mm/s"): lambda s: s * 25.4,
    ("L/min", "m3/h"): lambda s: s * 0.06,
    ("L/s", "m3/h"): lambda s: s * 3.6,
    ("gpm", "m3/h"): lambda s: s * 0.2271247,
    ("%", "pu"): lambda s: s * 0.01,
}


def assert_not_truth_path(path: str | Path) -> Path:
    """Reject paths inside ground-truth directories or truth CSV files (PS 4.5)."""
    resolved = Path(path)
    parts_lower = [part.lower() for part in resolved.parts]
    name_lower = resolved.name.lower()
    if "truth" in parts_lower or name_lower.startswith("truth_") or name_lower.endswith("_truth.csv"):
        raise ValueError(
            f"Refusing to ingest ground-truth file '{path}' into the pipeline (PS 4.5 leakage rule)"
        )
    return resolved


def strip_truth_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Remove any ground-truth columns before data enters preprocessing or modeling."""
    drop_cols = [col for col in df.columns if str(col).strip().lower() in TRUTH_COLUMNS]
    return df.drop(columns=drop_cols) if drop_cols else df.copy()


def convert_series_units(series: pd.Series, from_unit: str, to_unit: str) -> pd.Series:
    """Convert a numeric pandas Series from `from_unit` to `to_unit`."""
    numeric = pd.to_numeric(series, errors="coerce")
    if from_unit == to_unit:
        return numeric
    converter = _UNIT_CONVERTERS.get((from_unit, to_unit))
    if converter is None:
        raise ValueError(f"Unsupported unit conversion from '{from_unit}' to '{to_unit}'")
    return converter(numeric)


def _target_units(profile: Mapping[str, Any] | None) -> dict[str, str]:
    units = dict(PUMP_SIGNAL_UNITS)
    units.update(DEMO_SIGNAL_UNITS)
    if profile and "signals" in profile:
        for sig, spec in profile["signals"].items():
            if isinstance(spec, Mapping) and "unit" in spec:
                units[sig] = str(spec["unit"])
    return units


def normalize_telemetry_frame(
    df: pd.DataFrame,
    profile: Mapping[str, Any] | None = None,
    column_map: Mapping[str, str] | None = None,
    source_units: Mapping[str, str] | None = None,
    timestamp_col: str = "timestamp",
) -> pd.DataFrame:
    """Standardize column names, UTC timestamps, and physical units without truth leakage."""
    out = df.copy()
    if column_map:
        out = out.rename(columns=dict(column_map))

    if timestamp_col != "timestamp":
        if timestamp_col not in out.columns:
            raise ValueError(f"Missing timestamp column '{timestamp_col}'")
        out = out.rename(columns={timestamp_col: "timestamp"})

    if "timestamp" not in out.columns:
        raise ValueError("Telemetry frame must include a 'timestamp' column")

    out = strip_truth_columns(out)

    ts = pd.to_datetime(out["timestamp"], errors="coerce", utc=True)
    out["timestamp"] = ts.dt.tz_localize(None)
    out = out.dropna(subset=["timestamp"]).sort_values("timestamp").reset_index(drop=True)

    target_units = _target_units(profile)
    if source_units:
        for col, src_unit in source_units.items():
            if col in out.columns and col in target_units:
                out[col] = convert_series_units(out[col], src_unit, target_units[col])

    for col in out.columns:
        if col != "timestamp":
            out[col] = pd.to_numeric(out[col], errors="coerce")

    return out


def validate_schema(
    df: pd.DataFrame,
    profile: Mapping[str, Any] | None = None,
    required_signals: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Check presence of timestamp, required signal columns, and absence of truth columns."""
    cols = set(df.columns)
    truth_present = sorted(str(c) for c in cols if str(c).strip().lower() in TRUTH_COLUMNS)

    if required_signals is not None:
        expected = {"timestamp"} | set(required_signals)
    elif profile and "signals" in profile:
        expected = {"timestamp"} | set(profile["signals"])
    else:
        expected = {"timestamp"}

    missing = sorted(expected - cols)
    extra = sorted(cols - expected)
    return {
        "valid": len(missing) == 0 and len(truth_present) == 0,
        "missing_columns": missing,
        "extra_columns": extra,
        "truth_columns_present": truth_present,
        "row_count": int(len(df)),
    }
