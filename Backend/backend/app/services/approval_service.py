"""Human-in-the-loop: engineer decisions on the twin's recommendation."""
from __future__ import annotations

import asyncio

from .engine_service import EngineService


class ApprovalService:
    def __init__(self, engine: EngineService, *, lock: asyncio.Lock | None = None):
        self.engine = engine
        self._lock = lock or asyncio.Lock()

    def submit(
        self,
        decision: str,
        note: str = "",
        *,
        user: str = "shift_engineer",
        reason: str = "",
        new_action: str | None = None,
        repair_in_hours: float | None = None,
    ) -> dict:
        return self.engine.approve(
            decision,
            note,
            user=user,
            reason=reason,
            new_action=new_action,
            repair_in_hours=repair_in_hours,
        )

    async def submit_async(
        self,
        decision: str,
        note: str = "",
        *,
        user: str = "shift_engineer",
        reason: str = "",
        new_action: str | None = None,
        repair_in_hours: float | None = None,
    ) -> dict:
        async with self._lock:
            return await asyncio.to_thread(
                self.engine.approve,
                decision,
                note,
                user=user,
                reason=reason,
                new_action=new_action,
                repair_in_hours=repair_in_hours,
            )

    def latest(self):
        return self.engine.recommendation()["approval"]

    def audit(self, limit: int = 500) -> list[dict]:
        return self.engine.audit_export(limit=limit)
