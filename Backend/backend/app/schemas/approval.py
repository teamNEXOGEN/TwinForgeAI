from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ApprovalRequest(BaseModel):
    decision: Literal["approve", "reject", "modify"]
    note: str = Field("", max_length=1000)


class ApprovalRecord(BaseModel):
    decision: Literal["approve", "reject", "modify"]
    ts: int
    note: str = ""
    episode: int = 0
