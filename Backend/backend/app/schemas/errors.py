from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel


class ErrorBody(BaseModel):
    error: str
    code: str
    detail: Optional[Any] = None
