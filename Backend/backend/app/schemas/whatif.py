"""What-if: change load / ambient / maintenance timing and estimate consequences."""
from __future__ import annotations

from pydantic import BaseModel, Field


class WhatIfRequest(BaseModel):
    load_delta_pct: float = Field(0, ge=-50, le=60, description="Change in operating load, percentage points")
    ambient_delta_c: float = Field(0, ge=-20, le=30, description="Change in ambient temperature, deg C")
    delay_maintenance_days: float = Field(0, ge=0, le=60, description="Days maintenance is postponed")


class WhatIfBaseline(BaseModel):
    rul_hours: float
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
    recommendation: str
    factors: list[WhatIfFactor]
    trajectory: list[TrajectoryPoint]
    compute_ms: float
