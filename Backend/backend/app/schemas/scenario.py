from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class InjectRequest(BaseModel):
    scenario: str = Field(..., min_length=1, max_length=64)


class InjectResponse(BaseModel):
    ok: bool = True
    scenario: str


class SpeedRequest(BaseModel):
    speed: Optional[float] = None  # for action 'speed': multiplier; for action 'step': number of ticks


class ReplayStatus(BaseModel):
    ok: bool = True
    playing: bool
    speed: float
