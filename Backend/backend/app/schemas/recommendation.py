from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel

from .approval import ApprovalRecord


class Recommendation(BaseModel):
    action: str
    urgency: Literal["normal", "warning", "critical"]
    component: Optional[str]
    confidence: float
    explanation: list[str]
    cost_if_ignored_usd: int
    approval: Optional[ApprovalRecord] = None
