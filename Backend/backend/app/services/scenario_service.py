"""Scenario injection (thin wrapper so routes stay free of engine details)."""
from __future__ import annotations

import asyncio
from typing import Optional

from .engine_service import EngineService
from .replay_service import ReplayService


class ScenarioService:
    def __init__(
        self,
        engine: EngineService,
        replay: ReplayService,
        *,
        lock: Optional[asyncio.Lock] = None,
    ):
        self.engine = engine
        self.replay = replay
        self._lock = lock or asyncio.Lock()

    def list(self, include_extended: bool = True) -> list[str]:
        return self.engine.scenarios(include_extended=include_extended)

    def metadata(self, include_extended: bool = True) -> list[dict]:
        return self.engine.scenario_metadata(include_extended=include_extended)

    async def inject(
        self,
        name: str,
        *,
        severity: float = 1.0,
        onset_offset_h: float = 0.0,
        seed: Optional[int] = None,
    ) -> dict:
        async with self._lock:
            await asyncio.to_thread(
                self.engine.inject,
                name,
                severity=severity,
                onset_offset_h=onset_offset_h,
                seed=seed,
            )
            meta = await asyncio.to_thread(self.engine.get_scenario_metadata, name)
        await self.replay.publish_current()
        return {
            "ok": True,
            "scenario": name,
            "severity": float(severity),
            "onset_offset_h": float(onset_offset_h),
            "seed": seed,
            "fault_type": meta["fault_type"],
            "faults": meta["faults"],
            "expected_component": meta["expected_component"],
            "expected_components": meta["expected_components"],
            "expected_lead_time_h": meta["expected_lead_time_h"],
            "description": meta["description"],
            "challenge": meta["challenge"],
        }
