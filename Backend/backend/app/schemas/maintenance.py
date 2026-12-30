from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

WorkOrderStatus = Literal["open", "scheduled", "in_progress", "done", "cancelled"]


class WorkOrderCreate(BaseModel):
    component: Optional[str] = Field(None, description="Component id, e.g. bearings")
    action: str = Field(..., min_length=3, max_length=200)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    due_in_hours: Optional[float] = Field(None, ge=0, le=24 * 365)
    note: str = Field("", max_length=1000)


class WorkOrderUpdate(BaseModel):
    status: Optional[WorkOrderStatus] = None
    note: Optional[str] = Field(None, max_length=1000)


class WorkOrder(BaseModel):
    id: int
    created_ts: int
    component: Optional[str]
    action: str
    priority: str
    status: WorkOrderStatus
    due_in_hours: Optional[float]
    note: str
