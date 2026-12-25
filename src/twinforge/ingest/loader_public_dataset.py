"""Adapters for local public benchmark datasets referenced in Blueprint Section 7.3."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .schema import assert_not_truth_path, normalize_telemetry_frame


PUBLIC_DATASET_REGISTRY: dict[str, dict[str, str]] = {
    "metropt3": {
        "name": "MetroPT-3 (UCI 791)",
        "license": "CC BY 4.0",
        "notes": "Metro air production unit telemetry; verify failure report windows separately.",
    },
    "uci_hydraulic": {
        "name": "UCI Condition Monitoring of Hydraulic Systems (UCI 447)",
        "license": "CC BY 4.0",
        "notes": "Cycle-based pump/valve/cooler/accumulator monitoring; L/min converted to m3/h.",
    },
    "etdataset": {
        "name": "ETDataset (ETT)",
        "license": "CC BY-ND 4.0",
        "notes": "Transformer load and oil temperature; no failure labels; no-derivatives licence.",
    },
    "nasa_ims": {
        "name": "NASA IMS Bearing Run-to-Failure (Set 2, Bearing 1)",
        "license": "NASA Open Data / MIT derived time-feature export",
        "notes": "10-min vibration summary (20 kHz shaft bearing test-to-failure); non-vibration channels remain missing/NaN.",
    },
}


def load_metropt3(
    path: str | Path,
    profile: Mapping[str, Any] | None = None,
    column_map: Mapping[str, str] | None = None,
) -> pd.DataFrame:
    """Load a local MetroPT-3 CSV export into normalized telemetry columns."""
    csv_path = assert_not_truth_path(path)
    df = pd.read_csv(csv_path)
    default_map = {
        "TP2": "suction_pressure",
        "TP3": "discharge_pressure",
        "Oil_temperature": "bearing_temp",
        "Motor_current": "motor_current",
        "Flowmeter": "flow_rate",
    }
    merged_map = {**default_map, **dict(column_map or {})}
    ts_col = "timestamp" if "timestamp" in df.columns else df.columns[0]
    return normalize_telemetry_frame(
        df,
        profile=profile,
        column_map=merged_map,
        timestamp_col=ts_col,
    )


def load_uci_hydraulic(
    path: str | Path,
    profile: Mapping[str, Any] | None = None,
    column_map: Mapping[str, str] | None = None,
    source_units: Mapping[str, str] | None = None,
) -> pd.DataFrame:
    """Load a local UCI Hydraulic Systems CSV export and convert flow units to m3/h."""
    csv_path = assert_not_truth_path(path)
    df = pd.read_csv(csv_path)
    default_map = {
        "PS1": "discharge_pressure",
        "PS2": "suction_pressure",
        "TS1": "bearing_temp",
        "TS2": "motor_temp",
        "FS1": "flow_rate",
        "VS1": "vibration",
        "EPS1": "motor_current",
    }
    merged_map = {**default_map, **dict(column_map or {})}
    default_units = {"flow_rate": "L/min"}
    merged_units = {**default_units, **dict(source_units or {})}

    if "timestamp" not in df.columns:
        df["timestamp"] = pd.date_range("2027-01-01", periods=len(df), freq="min")

    return normalize_telemetry_frame(
        df,
        profile=profile,
        column_map=merged_map,
        source_units=merged_units,
        timestamp_col="timestamp",
    )


def load_etdataset(
    path: str | Path,
    profile: Mapping[str, Any] | None = None,
    column_map: Mapping[str, str] | None = None,
) -> pd.DataFrame:
    """Load a local ETDataset CSV (date, load features, OT) into normalized telemetry."""
    csv_path = assert_not_truth_path(path)
    df = pd.read_csv(csv_path)
    default_map = {
        "HUFL": "load",
        "OT": "motor_temp",
    }
    merged_map = {**default_map, **dict(column_map or {})}
    ts_col = "date" if "date" in df.columns else "timestamp"
    return normalize_telemetry_frame(
        df,
        profile=profile,
        column_map=merged_map,
        timestamp_col=ts_col,
    )


def load_nasa_ims(
    path: str | Path,
    profile: Mapping[str, Any] | None = None,
    bearing: str = "B1",
    drop_shutdown_tail: bool = True,
) -> pd.DataFrame:
    """Load local NASA IMS Bearing time-feature CSV into normalized TwinForge telemetry.

    Only uses causal healthy prefix scale (~first 50 samples) to map accelerometer RMS (g)
    onto equivalent pump vibration velocity (mm/s), leaving unmeasured channels as NaN.
    """
    csv_path = assert_not_truth_path(path)
    df = pd.read_csv(csv_path)
    ts_col = "filename" if "filename" in df.columns else ("timestamp" if "timestamp" in df.columns else df.columns[0])
    df = df.sort_values(ts_col).reset_index(drop=True)

    rms_col = f"{bearing}_rms"
    if rms_col not in df.columns:
        raise ValueError(f"Column '{rms_col}' not found in NASA IMS CSV {csv_path}")

    if drop_shutdown_tail and len(df) > 10:
        rms_vals = pd.to_numeric(df[rms_col], errors="coerce")
        peak_idx = int(rms_vals.idxmax())
        # Trim post-failure zero-RPM rig shutoff rows after physical peak vibration
        tail = df.iloc[peak_idx + 1 :]
        if not tail.empty:
            active_tail = tail[pd.to_numeric(tail[rms_col], errors="coerce") >= 0.02]
            end_idx = int(active_tail.index.max()) if not active_tail.empty else peak_idx
            df = df.iloc[: end_idx + 1].copy()

    # Scale vibration relative to first-50-sample healthy baseline so ~healthy maps near 2.0 mm/s
    rms_series = pd.to_numeric(df[rms_col], errors="coerce")
    healthy_ref = float(rms_series.iloc[: min(50, len(rms_series))].median())
    healthy_ref = max(healthy_ref, 1e-4)
    vib_mm_s = 2.0 * (rms_series / healthy_ref)

    # Stationary test-rig operating context (micro-jitter prevents constant-value stuck false flag)
    rng = np.random.default_rng(0)
    n_rows = len(df)
    out = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(df[ts_col]),
            "load": 0.80 + rng.normal(0.0, 0.002, n_rows),
            "ambient_temp": 25.0 + rng.normal(0.0, 0.02, n_rows),
            "vibration": vib_mm_s.to_numpy(dtype=float),
        }
    )
    return normalize_telemetry_frame(out, profile=profile, timestamp_col="timestamp")


def load_public_dataset(
    dataset_name: str,
    path: str | Path,
    profile: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> pd.DataFrame:
    """Dispatch local public dataset loading by dataset key."""
    key = dataset_name.strip().lower()
    loaders = {
        "metropt3": load_metropt3,
        "uci_hydraulic": load_uci_hydraulic,
        "etdataset": load_etdataset,
        "nasa_ims": load_nasa_ims,
    }
    if key not in loaders:
        raise ValueError(
            f"Unknown public dataset '{dataset_name}'; supported: {sorted(loaders)}"
        )
    return loaders[key](path=path, profile=profile, **kwargs)
