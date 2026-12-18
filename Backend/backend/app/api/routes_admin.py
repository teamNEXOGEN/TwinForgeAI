from __future__ import annotations

import time

from fastapi import APIRouter, Depends

from ..config import Settings
from ..dependencies import get_engine, get_manager, get_repo, get_settings
from ..services.broadcast import ConnectionManager
from ..services.engine_service import EngineService
from ..storage.repository import Repository

router = APIRouter(tags=["admin"])
_STARTED = time.time()


@router.get("/health", summary="Liveness and basic status")
def health(
    settings: Settings = Depends(get_settings),
    engine: EngineService = Depends(get_engine),
    repo: Repository = Depends(get_repo),
    manager: ConnectionManager = Depends(get_manager),
):
    s = engine.current()
    db_ok = repo.db.ping()
    return {
        "status": "ok" if db_ok else "degraded",
        "mode": settings.engine,
        "version": settings.version,
        "db": "ok" if db_ok else "error",
        "tick": s["tick"],
        "playing": engine.playback.playing,
        "ws_clients": manager.count,
        "uptime_s": round(time.time() - _STARTED, 1),
    }


@router.get("/admin/stats", summary="Storage, latency, and AI/ML agent status statistics")
def stats(engine: EngineService = Depends(get_engine), repo: Repository = Depends(get_repo)):
    agent_svc = getattr(engine.engine, "agent_service", None)
    return {
        "stored_states": repo.count_states(),
        "api_latency": engine.latency.summary(),
        "episode": engine.engine.episode,
        "agents_available": bool(getattr(agent_svc, "available", False)),
        "last_agent_run": getattr(agent_svc, "last_run", None),
    }
