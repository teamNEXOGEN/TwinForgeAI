"""Physical centrifugal water pump telemetry ingestion, SCADA alias mapping, and load inference."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .schema import assert_not_truth_path, normalize_telemetry_frame

# Common industrial SCADA / PLC / IoT sensor tag aliases for centrifugal water pumps.
PHYSICAL_PUMP_ALIASES: dict[str, str] = {
    "ts": "timestamp",
    "time": "timestamp",
    "datetime": "timestamp",
    "date_time": "timestamp",
    "demand": "load",
    "valve_opening": "load",
    "load_pu": "load",
    "amb_temp": "ambient_temp",
    "ambient": "ambient_temp",
    "t_ambient": "ambient_temp",
    "t_amb": "ambient_temp",
    "vib": "vibration",
    "vibration_rms": "vibration",
    "rms_vibration": "vibration",
    "rms_velocity": "vibration",
    "bearing_temperature": "bearing_temp",
    "t_bearing": "bearing_temp",
    "de_bearing_temp": "bearing_temp",
    "motor_temperature": "motor_temp",
    "t_motor": "motor_temp",
    "winding_temp": "motor_temp",
    "p_suction": "suction_pressure",
    "suction_press": "suction_pressure",
    "inlet_pressure": "suction_pressure",
    "p_discharge": "discharge_pressure",
    "discharge_press": "discharge_pressure",
    "outlet_pressure": "discharge_pressure",
    "flow": "flow_rate",
    "flowrate": "flow_rate",
    "q_m3h": "flow_rate",
    "speed": "rpm",
    "speed_rpm": "rpm",
    "motor_rpm": "rpm",
    "current": "motor_current",
    "i_motor": "motor_current",
    "amps": "motor_current",
    "leakage": "seal_leakage",
    "seal_leak": "seal_leakage",
}


def infer_pump_load(
    df: pd.DataFrame,
    rated_flow_m3h: float = 100.0,
    rated_rpm: float = 1480.0,
    no_load_current_a: float = 4.5,
    nominal_current_a: float = 18.0,
) -> pd.Series:
    """Infer normalized operating load (pu) when a physical pump lacks a direct load meter.

    Uses flow_rate / (rated_flow * rpm / rated_rpm) when flow is available, falling back
    to normalized motor current.
    """
    if "flow_rate" in df.columns and df["flow_rate"].notna().any():
        flow = pd.to_numeric(df["flow_rate"], errors="coerce")
        if "rpm" in df.columns and df["rpm"].notna().any():
            speed_ratio = (pd.to_numeric(df["rpm"], errors="coerce") / float(rated_rpm)).clip(lower=0.2)
        else:
            speed_ratio = 1.0
        est = flow / (float(rated_flow_m3h) * speed_ratio)
        return est.clip(lower=0.0, upper=1.5)

    if "motor_current" in df.columns and df["motor_current"].notna().any():
        amps = pd.to_numeric(df["motor_current"], errors="coerce")
        span = max(float(nominal_current_a) - float(no_load_current_a), 1e-3)
        est = ((amps - float(no_load_current_a)) / span).clip(lower=0.0) ** (1.0 / 1.15)
        return est.clip(lower=0.0, upper=1.5)

    raise ValueError("Cannot infer operating load: neither 'load', 'flow_rate', nor 'motor_current' is usable")


def load_physical_pump_telemetry(
    source: str | Path | pd.DataFrame,
    profile: Mapping[str, Any] | None = None,
    column_map: Mapping[str, str] | None = None,
    source_units: Mapping[str, str] | None = None,
    timestamp_col: str = "timestamp",
    default_ambient_c: float = 25.0,
    rated_flow_m3h: float = 100.0,
    rated_rpm: float = 1480.0,
) -> pd.DataFrame:
    """Ingest and standardize physical centrifugal water pump telemetry (CSV or DataFrame).

    - Rejects ground-truth paths and strips any truth columns.
    - Maps common industrial SCADA column aliases to canonical TwinForgeAI names.
    - Converts physical units (psi/kPa/bar, degF/K/degC, gpm/L/min/m3/h, in/s/m/s/mm/s).
    - Infers operating `load` and defaults `ambient_temp` if unmetered on the physical asset.
    """
    if isinstance(source, (str, Path)):
        csv_path = assert_not_truth_path(source)
        raw = pd.read_csv(csv_path)
    else:
        raw = source.copy()

    # Case-insensitive matching against known physical pump aliases
    auto_map: dict[str, str] = {}
    for col in raw.columns:
        key = str(col).strip().lower().replace(" ", "_").replace("-", "_")
        if key in PHYSICAL_PUMP_ALIASES and PHYSICAL_PUMP_ALIASES[key] not in raw.columns:
            auto_map[str(col)] = PHYSICAL_PUMP_ALIASES[key]

    merged_map = {**auto_map, **dict(column_map or {})}
    if timestamp_col not in raw.columns and "timestamp" not in merged_map.values():
        for cand in ("timestamp", "ts", "time", "datetime", "date_time"):
            if cand in raw.columns:
                timestamp_col = cand
                break

    norm = normalize_telemetry_frame(
        raw,
        profile=profile,
        column_map=merged_map,
        source_units=source_units,
        timestamp_col=timestamp_col if timestamp_col in raw.columns else "timestamp",
    )

    if "load" not in norm.columns or not norm["load"].notna().any():
        norm["load"] = infer_pump_load(
            norm,
            rated_flow_m3h=rated_flow_m3h,
            rated_rpm=rated_rpm,
        )

    if "ambient_temp" not in norm.columns or not norm["ambient_temp"].notna().any():
        norm["ambient_temp"] = float(default_ambient_c)

    # Ensure all profiled signal columns exist (missing optional sensors become NaN -> handled gracefully)
    if profile and "signals" in profile:
        for sig in profile["signals"]:
            if sig not in norm.columns:
                norm[sig] = np.nan

    return norm
