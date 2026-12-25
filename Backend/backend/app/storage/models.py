"""Plain row types returned by the repository (kept separate from the API schemas)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class EventRow:
    ts: int
    level: str
    message: str


@dataclass(frozen=True)
class ApprovalRow:
    ts: int
    decision: str
    note: str
    episode: int
    id: int = 0
    user: str = "shift_engineer"
    reason: str = ""
    before_action: str = ""
    after_action: str = ""
    before_health: Optional[float] = None
    after_health: Optional[float] = None
    component: Optional[str] = None
    work_order_id: Optional[int] = None
    scheduled_for_h: Optional[float] = None


@dataclass(frozen=True)
class WorkOrderRow:
    id: int
    created_ts: int
    component: Optional[str]
    action: str
    priority: str
    status: str
    due_in_hours: Optional[float]
    note: str
