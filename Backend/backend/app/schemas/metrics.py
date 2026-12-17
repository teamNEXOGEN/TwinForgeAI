"""Performance evidence. A field is null when there is not yet enough data to measure it honestly."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class Metrics(BaseModel):
    precision: Optional[float] = None
    recall: Optional[float] = None
    f1: Optional[float] = None
    false_alarm_rate: Optional[float] = None
    detection_latency_s: Optional[float] = None
    rul_mae_h: Optional[float] = None
    warning_lead_time_h: Optional[float] = None
    api_p95_ms: Optional[float] = None
    cycle_p95_ms: Optional[float] = None
    samples: int = 0
    note: str = ""


class TruthPoint(BaseModel):
    tick: int
    scenario: str
    truth_rul: float
    predicted_p50: float
    predicted_p10: float
    predicted_p90: float


class TruthSummary(BaseModel):
    mae_h: Optional[float]
    coverage: Optional[float]
    n: int


class RulVsTruth(BaseModel):
    series: list[TruthPoint]
    summary: TruthSummary
    note: str
