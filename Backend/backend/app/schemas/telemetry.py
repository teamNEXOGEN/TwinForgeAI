"""Telemetry input: one multi-sensor reading ingested into the twin."""
from __future__ import annotations

import math
from typing import Optional

from pydantic import AliasChoices, BaseModel, Field, field_validator

# The six monitored process sensors (order is used for charts and scoring).
SENSOR_KEYS = (
    "vibration_mm_s",
    "bearing_temp_c",
    "motor_current_a",
    "discharge_pressure_bar",
    "suction_pressure_bar",
    "flow_m3h",
)

# Plausible physical range per sensor. Values outside are rejected as bad input, not scored.
SENSOR_RANGE = {
    "vibration_mm_s": (0.0, 60.0),
    "bearing_temp_c": (-20.0, 200.0),
    "motor_current_a": (0.0, 500.0),
    "discharge_pressure_bar": (-1.0, 40.0),
    "suction_pressure_bar": (-1.0, 20.0),
    "flow_m3h": (0.0, 1000.0),
}

EXTRA_SENSOR_RANGE = {
    "motor_temp_c": (-20.0, 220.0),
    "seal_leakage_ml_min": (0.0, 100.0),
}


class TelemetryReading(BaseModel):
    """A reading. Absent or null sensors are marked missing/dropout rather than fabricated."""

    vibration_mm_s: Optional[float] = None
    bearing_temp_c: Optional[float] = None
    motor_current_a: Optional[float] = None
    discharge_pressure_bar: Optional[float] = None
    suction_pressure_bar: Optional[float] = None
    flow_m3h: Optional[float] = None
    motor_temp_c: Optional[float] = Field(
        None,
        validation_alias=AliasChoices("motor_temp_c", "motor_temp"),
    )
    seal_leakage_ml_min: Optional[float] = Field(
        None,
        validation_alias=AliasChoices("seal_leakage_ml_min", "seal_leakage"),
    )
    load_pct: float = Field(..., ge=0, le=150, description="Operating load, % of rated")
    ambient_temp_c: float = Field(28.0, ge=-40, le=70)
    speed_rpm: float = Field(2900.0, ge=0, le=6000)

    @field_validator(*SENSOR_KEYS)
    @classmethod
    def _physical(cls, v, info):
        if v is None:
            return v
        if not math.isfinite(v):
            raise ValueError("must be a finite number")
        lo, hi = SENSOR_RANGE[info.field_name]
        if not lo <= v <= hi:
            raise ValueError(f"outside physical range {lo}..{hi}")
        return v

    @field_validator("motor_temp_c", "seal_leakage_ml_min")
    @classmethod
    def _physical_extra(cls, v, info):
        if v is None:
            return v
        if not math.isfinite(v):
            raise ValueError("must be a finite number")
        lo, hi = EXTRA_SENSOR_RANGE[info.field_name]
        if not lo <= v <= hi:
            raise ValueError(f"outside physical range {lo}..{hi}")
        return v

    def sensors(self) -> dict[str, Optional[float]]:
        return {k: getattr(self, k) for k in SENSOR_KEYS}
