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
