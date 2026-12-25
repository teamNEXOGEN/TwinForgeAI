from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel

from .approval import ApprovalRecord


class FactorAttribution(BaseModel):
    name: str
    value: float
    unit: str = ""


class Recommendation(BaseModel):
    action: str
    ai_action: Optional[str] = None
    review_status: Optional[str] = None
    urgency: Literal["normal", "warning", "critical"]
    component: Optional[str]
    confidence: float
    explanation: list[str]
    cost_if_ignored_usd: int
    approval: Optional[ApprovalRecord] = None
    optimal_repair_at_h: Optional[int] = None
    expected_cost_usd: Optional[int] = None
    downtime_avoided_h: Optional[float] = None
    act_by_hours: Optional[float] = None
    top_factors: list[FactorAttribution] = []
    work_order: Optional[dict[str, Any]] = None
    optimizer_assumptions: list[str] = []
