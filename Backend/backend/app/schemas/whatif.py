"""What-if: change load, ambient temp, component degradation, sensor faults, or maintenance delay."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class WhatIfRequest(BaseModel):
    load_delta_pct: float = Field(0, ge=-50, le=60, description="Change in operating load, percentage points")
    ambient_delta_c: float = Field(0, ge=-20, le=30, description="Change in ambient temperature, deg C")
    delay_maintenance_days: float = Field(0, ge=0, le=60, description="Days maintenance is postponed")
    component: str = Field("bearings", description="Target subsystem for degradation shock")
    extra_damage_pct: float = Field(0, ge=0, le=80, description="Injected degradation shock, percentage points")
    sensor_fault: Literal["none", "stuck", "dropout", "drift"] = Field("none", description="Simulated sensor disruption")
    repair_at_h: Optional[float] = Field(None, ge=0, le=336, description="Planned repair hour within the forecast horizon")


class WhatIfBaseline(BaseModel):
    rul_hours: Optional[float] = None
    risk: float
    downtime_hours: float
    cost_usd: int


class WhatIfFactor(BaseModel):
    name: str
    weight: float


class TrajectoryPoint(BaseModel):
    day: int
    baseline_risk: float
    scenario_risk: float
    risk_min: Optional[float] = None
    risk_max: Optional[float] = None


class OptimizerCurvePoint(BaseModel):
    repair_at_h: int
    expected_cost_usd: int
    expected_downtime_h: float
    failure_probability: float
    within_lead_time: bool = False


class OptimizerCurve(BaseModel):
    optimal_repair_at_h: int
    chosen_repair_at_h: Optional[int] = None
    lead_time_h: float = 12.0
    points: list[OptimizerCurvePoint] = []


class SensitivityRange(BaseModel):
    min: Optional[float] = None
    baseline: Optional[float] = None
    max: Optional[float] = None


class SensitivityCase(BaseModel):
    load_exponent: float
    ambient_rate_per_degC: float
    acceleration_factor: float
    hours_to_limit: Optional[int] = None
    peak_index: float
    rul_hours: Optional[float] = None
    risk: float
    downtime_hours: float
    cost_usd: int


class SensitivityBand(BaseModel):
    load_exponents: list[float]
    ambient_rates_per_degC: list[float]
    baseline_params: dict[str, float]
    risk: SensitivityRange
    rul_hours: SensitivityRange
    hours_to_limit: SensitivityRange
    peak_index: SensitivityRange
    downtime_hours: SensitivityRange
    cost_usd: SensitivityRange
    cases: list[SensitivityCase] = []


class WhatIfResponse(BaseModel):
    inputs: WhatIfRequest
    baseline: WhatIfBaseline
    result: WhatIfBaseline
    rul_reason: Optional[str] = None
    downtime_avoided_h: float = 0.0
    net_savings_usd: int = 0
    recommendation: str
    act_by_hours: Optional[float] = None
    factors: list[WhatIfFactor]
    trajectory: list[TrajectoryPoint]
    sensitivity_band: Optional[SensitivityBand] = None
    optimizer_curve: Optional[OptimizerCurve] = None
    extrapolating: bool = False
    assumptions: list[str] = []
    compute_ms: float
