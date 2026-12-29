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
    rul_display_mode: Optional[str] = None
    rul_reliable: Optional[bool] = None
    out_of_envelope_score: Optional[float] = None
    rul_widening_factor: Optional[float] = None
    rul_rate_per_h: Optional[float] = None
    prior_rul: Optional[float] = None
    risk: float
    series: list[ForecastPoint]
