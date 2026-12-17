from __future__ import annotations

from pydantic import BaseModel

from .state import RulBand


class ForecastPoint(BaseModel):
    tick: int
    risk: float
    rul_p50: float
    rul_p10: float
    rul_p90: float


class Forecast(BaseModel):
    rul_hours: RulBand
    risk: float
    series: list[ForecastPoint]
