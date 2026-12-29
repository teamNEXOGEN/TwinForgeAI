"""Per-session digital twins keyed by `session_id`, with per-session locks and idle reaping."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import time
from typing import Optional

from ..config import Settings
from ..core.logging import get_logger
from ..core.middleware import LatencyTracker
from ..storage.repository import Repository
from .approval_service import ApprovalService
from .broadcast import ConnectionManager
from .engine_service import EngineService
from .replay_service import ReplayService
from .scenario_service import ScenarioService

log = get_logger("sessions")


@dataclass
class TwinSession:
    session_id: str
    engine: EngineService
    replay: ReplayService
    scenarios: ScenarioService
    approvals: ApprovalService
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    created_at: float = field(default_factory=time.monotonic)
    last_active: float = field(default_factory=time.monotonic)

    def touch(self) -> None:
        self.last_active = time.monotonic()


class SessionManager:
    """Manages isolated digital twin instances per `session_id` with idle timeout reaping."""

    def __init__(
        self,
        settings: Settings,
        repo: Repository,
        manager: ConnectionManager,
        latency: LatencyTracker,
        *,
        default_engine: Optional[EngineService] = None,
    ):
        self.settings = settings
        self.repo = repo
        self.manager = manager
        self.latency = latency
        self._sessions: dict[str, TwinSession] = {}
        self._reaper_task: Optional[asyncio.Task] = None
        self._create_lock = asyncio.Lock()

        if default_engine is not None:
            self._register_existing("default", default_engine)

    def _register_existing(self, session_id: str, engine: EngineService) -> TwinSession:
        lock = asyncio.Lock()
        replay = ReplayService(
            engine,
            self.manager,
            self.settings,
            lock=lock,
            session_id=session_id,
        )
        sess = TwinSession(
            session_id=session_id,
            engine=engine,
            replay=replay,
            scenarios=ScenarioService(engine, replay, lock=lock),
            approvals=ApprovalService(engine, lock=lock),
            lock=lock,
        )
        self._sessions[session_id] = sess
        return sess

    def _create_session_sync(self, session_id: str) -> TwinSession:
        engine = EngineService(self.settings, self.repo, self.latency)
        sess = self._register_existing(session_id, engine)
        return sess

    def get_sync(self, session_id: str = "default") -> TwinSession:
        """Synchronous lookup/creation used by sync dependencies."""
        sid = session_id or "default"
        sess = self._sessions.get(sid)
        if sess is not None:
            sess.touch()
            return sess
        sess = self._create_session_sync(sid)
        if self._reaper_task is not None and not self._reaper_task.done():
            sess.replay.start()
        return sess

    async def get_or_create(self, session_id: str = "default") -> TwinSession:
        sid = session_id or "default"
        sess = self._sessions.get(sid)
        if sess is not None:
            sess.touch()
            return sess
        async with self._create_lock:
            sess = self._sessions.get(sid)
            if sess is not None:
                sess.touch()
                return sess
            # Evict oldest idle session if cap reached
            await self._evict_if_full()
            sess = await asyncio.to_thread(self._create_session_sync, sid)
            sess.replay.start()
            log.info("created isolated twin session=%s (active=%d)", sid, len(self._sessions))
            return sess

    async def _evict_if_full(self) -> None:
        if len(self._sessions) < self.settings.max_sessions:
            return
        candidates = [
            s for sid, s in self._sessions.items()
            if sid != "default" and self.manager.session_count(sid) == 0
        ]
        if not candidates:
            return
        victim = min(candidates, key=lambda s: s.last_active)
        await self._close_session(victim.session_id, reason="max_sessions")

    async def _close_session(self, session_id: str, reason: str = "idle") -> None:
        sess = self._sessions.pop(session_id, None)
        if sess is not None:
            await sess.replay.stop()
            log.info("reaped twin session=%s (reason=%s, remaining=%d)", session_id, reason, len(self._sessions))

    async def reap_expired(self) -> int:
        now = time.monotonic()
        timeout = float(self.settings.session_idle_timeout_s)
        expired = [
            sid
            for sid, s in list(self._sessions.items())
            if sid != "default"
            and (now - s.last_active) > timeout
            and self.manager.session_count(sid) == 0
        ]
        for sid in expired:
            await self._close_session(sid, reason="idle_timeout")
        return len(expired)

    def start(self) -> None:
        for sess in self._sessions.values():
            sess.replay.start()
        if self._reaper_task is None or self._reaper_task.done():
            self._reaper_task = asyncio.get_running_loop().create_task(self._reaper_loop(), name="twin-session-reaper")

    async def _reaper_loop(self) -> None:
        interval = min(15.0, max(0.5, float(self.settings.session_idle_timeout_s) / 2.0))
        while True:
            await asyncio.sleep(interval)
            try:
                await self.reap_expired()
            except Exception:
                log.exception("session reaper error")

    async def stop(self) -> None:
        if self._reaper_task:
            self._reaper_task.cancel()
            try:
                await self._reaper_task
            except asyncio.CancelledError:
                pass
            self._reaper_task = None
        for sid in list(self._sessions.keys()):
            await self._close_session(sid, reason="shutdown")

    def summary(self) -> list[dict]:
        now = time.monotonic()
        return [
            {
                "session_id": sid,
                "tick": s.engine.current()["tick"],
                "scenario": s.engine.current()["scenario"],
                "ws_clients": self.manager.session_count(sid),
                "idle_s": round(now - s.last_active, 1),
            }
            for sid, s in self._sessions.items()
        ]
