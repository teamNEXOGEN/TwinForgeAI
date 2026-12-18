"""Scenario injection (thin wrapper so routes stay free of engine details)."""
from __future__ import annotations

from .engine_service import EngineService
from .replay_service import ReplayService


class ScenarioService:
    def __init__(self, engine: EngineService, replay: ReplayService):
        self.engine = engine
        self.replay = replay

    def list(self) -> list[str]:
        return self.engine.scenarios()

    async def inject(self, name: str) -> dict:
        self.engine.inject(name)
        await self.replay.publish_current()
        return {"ok": True, "scenario": name}
