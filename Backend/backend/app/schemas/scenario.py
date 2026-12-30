from __future__ import annotations

import math
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class InjectRequest(BaseModel):
    scenario: str = Field(..., min_length=1, max_length=64, description="Scenario name from /api/scenarios")
    severity: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Fault degradation severity scaling factor in [0.0, 1.0]",
    )
    onset_offset_h: float = Field(
        default=0.0,
        ge=-24.0,
        le=72.0,
        description="Offset in twin-hours applied to scenario fault onset time",
    )
    seed: Optional[int] = Field(
        default=None,
        ge=0,
        description="Optional episode RNG seed override for deterministic replay",
    )

    @field_validator("severity", "onset_offset_h")
    @classmethod
    def _must_be_finite(cls, v: float) -> float:
        if not math.isfinite(float(v)):
            raise ValueError("value must be finite")
        return float(v)


class InjectResponse(BaseModel):
    ok: bool = True
    scenario: str
    severity: float = 1.0
    onset_offset_h: float = 0.0
    seed: Optional[int] = None
    fault_type: str = "none"
    faults: list[str] = Field(default_factory=list)
    expected_component: Optional[str] = None
    expected_components: list[str] = Field(default_factory=list)
    expected_lead_time_h: Optional[float] = None
    description: str = ""
    challenge: str = ""


class ScenarioMetadata(BaseModel):
    name: str
    description: str = ""
    challenge: str = ""
    fault_type: str = "none"
    faults: list[str] = Field(default_factory=list)
    expected_component: Optional[str] = None
    expected_components: list[str] = Field(default_factory=list)
    expected_lead_time_h: Optional[float] = None
    shape: str = "power"
    has_disruption: bool = False
    is_core: bool = True


class SpeedRequest(BaseModel):
    speed: Optional[float] = None  # for action 'speed': multiplier; for action 'step': number of ticks


class ReplayStatus(BaseModel):
    ok: bool = True
    playing: bool
    speed: float
