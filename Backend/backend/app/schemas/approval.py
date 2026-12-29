from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class ApprovalRequest(BaseModel):
    decision: Literal["approve", "reject", "modify"]
    note: str = Field("", max_length=1000)
    reason: Optional[str] = Field(None, max_length=1000)
    user: str = Field("shift_engineer", min_length=1, max_length=100)
    new_action: Optional[str] = Field(None, max_length=200)
    repair_in_hours: Optional[float] = Field(None, ge=0.0, le=336.0)


class ApprovalRecord(BaseModel):
    id: int = 0
    decision: Literal["approve", "reject", "modify"]
    ts: int
    note: str = ""
    user: str = "shift_engineer"
    reason: str = ""
    before_action: str = ""
    after_action: str = ""
    before_health: Optional[float] = None
    after_health: Optional[float] = None
    component: Optional[str] = None
    work_order_id: Optional[int] = None
    scheduled_for_h: Optional[float] = None
    episode: int = 0
