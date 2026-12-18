from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class Event(BaseModel):
    ts: int
    level: Literal["info", "warning", "critical"]
    message: str
