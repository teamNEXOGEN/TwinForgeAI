"""Playback loop: advances the twin on a timer and pushes each state to WebSocket clients."""
from __future__ import annotations

import asyncio
import time
from typing import Optional

from ..config import Settings
from ..core.errors import ValidationFailure
from ..core.logging import get_logger
from .broadcast import ConnectionManager
from .engine_service import EngineService

log = get_logger("replay")


class ReplayService:
    def __init__(
        self,
        engine: EngineService,
        manager: ConnectionManager,
        settings: Settings,
        *,
        lock: Optional[asyncio.Lock] = None,
        session_id: str = "default",
    ):
        self.engine = engine
        self.manager = manager
        self.settings = settings
        self._lock = lock or asyncio.Lock()
        self.session_id = session_id
        self._task: Optional[asyncio.Task] = None

    @property
    def playing(self) -> bool:
        return self.engine.playback.playing

    @property
    def speed(self) -> float:
        return self.engine.playback.speed

    def status(self) -> dict:
        return {"ok": True, "playing": self.playing, "speed": self.speed}

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(
                self._loop(), name=f"twin-loop-{self.session_id}"
            )

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(self) -> None:
        log.info("playback loop started (session=%s)", self.session_id)
        while True:
            await asyncio.sleep(self.settings.tick_seconds / self.speed)
            if not self.playing:
                continue
            try:
                t0 = time.perf_counter()
                async with self._lock:
                    state = await asyncio.to_thread(self.engine.step)
                    state_v2 = await asyncio.to_thread(self.engine.current_v2)
                await self.manager.broadcast(
                    {"type": "state", "data": state},
                    {"type": "state_v2", "data": state_v2},
                    session_id=self.session_id if self.session_id != "default" else None,
                )
                if hasattr(self.engine, "record_ws_latency"):
                    self.engine.record_ws_latency((time.perf_counter() - t0) * 1000.0)
            except Exception:  # one bad tick must not kill the live loop
                log.exception("tick failed (session=%s)", self.session_id)

    # ---- commands ----------------------------------------------------------------
    async def play(self) -> dict:
        self.engine.playback.playing = True
        await self.publish_current()
        return self.status()

    async def pause(self) -> dict:
        self.engine.playback.playing = False
        await self.publish_current()
        return self.status()

    async def set_speed(self, speed: Optional[float]) -> dict:
        lo, hi = self.settings.min_speed, self.settings.max_speed
        if speed is None or not lo <= speed <= hi:
            raise ValidationFailure(f"speed must be between {lo} and {hi}")
        self.engine.playback.speed = float(speed)
        await self.publish_current()
        return self.status()

    async def reset(self) -> dict:
        async with self._lock:
            state = await asyncio.to_thread(self.engine.reset)
            state_v2 = await asyncio.to_thread(self.engine.current_v2)
        await self.manager.broadcast(
            {"type": "state", "data": state},
            {"type": "state_v2", "data": state_v2},
            session_id=self.session_id if self.session_id != "default" else None,
        )
        return self.status()

    async def step(self, n: int = 1) -> dict:
        """Advance n ticks manually off the event loop (works while paused: used by tests and demos)."""
        count = max(1, min(n, 500))

        def _run_steps() -> tuple[dict, dict, float]:
            last_t0 = time.perf_counter()
            st: dict = {}
            for _ in range(count):
                last_t0 = time.perf_counter()
                st = self.engine.step()
            return st, self.engine.current_v2(), last_t0

        async with self._lock:
            state, state_v2, last_step_t0 = await asyncio.to_thread(_run_steps)
        await self.manager.broadcast(
            {"type": "state", "data": state},
            {"type": "state_v2", "data": state_v2},
            session_id=self.session_id if self.session_id != "default" else None,
        )
        if hasattr(self.engine, "record_ws_latency"):
            self.engine.record_ws_latency((time.perf_counter() - last_step_t0) * 1000.0)
        return {**self.status(), "tick": state["tick"]}

    async def publish_current(self) -> None:
        """Push the current state now (after inject/reset), even while paused."""
        cur = await asyncio.to_thread(self.engine.current)
        cur_v2 = await asyncio.to_thread(self.engine.current_v2)
        await self.manager.broadcast(
            {"type": "state", "data": cur},
            {"type": "state_v2", "data": cur_v2},
            session_id=self.session_id if self.session_id != "default" else None,
        )
