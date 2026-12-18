"""Human-in-the-loop: engineer decisions on the twin's recommendation."""
from __future__ import annotations

from .engine_service import EngineService


class ApprovalService:
    def __init__(self, engine: EngineService):
        self.engine = engine

    def submit(self, decision: str, note: str) -> dict:
        return self.engine.approve(decision, note)

    def latest(self):
        return self.engine.recommendation()["approval"]
