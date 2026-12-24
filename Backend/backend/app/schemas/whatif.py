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


class WhatIfResponse(BaseModel):
    inputs: WhatIfRequest
    baseline: WhatIfBaseline
    result: WhatIfBaseline
    rul_reason: Optional[str] = None
    downtime_avoided_h: float = 0.0
    net_savings_usd: int = 0
    recommendation: str
    factors: list[WhatIfFactor]
    trajectory: list[TrajectoryPoint]
    extrapolating: bool = False
    assumptions: list[str] = []
    compute_ms: float
