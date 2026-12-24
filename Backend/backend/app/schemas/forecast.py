from __future__ import annotations

from typing import Optional

from pydantic import BaseModel

from .state import RulBand


class ForecastPoint(BaseModel):
    tick: int
    risk: float
    rul_p50: Optional[float] = None
    rul_p10: Optional[float] = None
    rul_p90: Optional[float] = None
    rul_reason: Optional[str] = None


class Forecast(BaseModel):
    rul_hours: RulBand
    rul_reason: Optional[str] = None
    prior_rul: Optional[float] = None
    risk: float
    series: list[ForecastPoint]
