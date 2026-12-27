from __future__ import annotations

import asyncio
import time
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from ..config import Settings
from ..dependencies import (
    get_engine,
    get_manager,
    get_replay,
    get_repo,
    get_session_lock,
    get_settings,
    require_judge,
    require_operator,
)
from ..services.broadcast import ConnectionManager
from ..services.engine_service import EngineService
from ..services.replay_service import ReplayService
from ..storage.repository import Repository

router = APIRouter(tags=["admin"])
_STARTED = time.time()


@router.get("/health", summary="Liveness, engine/model verification status, and dependency versions")
def health(
    settings: Settings = Depends(get_settings),
    engine: EngineService = Depends(get_engine),
    repo: Repository = Depends(get_repo),
    manager: ConnectionManager = Depends(get_manager),
):
    s = engine.current()
    details = engine.health_report()
    db_ok = repo.db.ping()
    uptime = round(time.time() - _STARTED, 1)
    status = "degraded" if (not db_ok or details["degraded"]) else "ok"
    payload = {
        "status": status,
        "engine": details["engine"],
        "mode": s.get("engine_mode", details["engine"]),
        "engine_mode": s.get("engine_mode", details["engine"]),
        "is_fallback": bool(s.get("is_fallback", False)) or details["degraded"],
        "forecaster_loaded": bool(s.get("forecaster_loaded", False)),
        "models": details["models"],
        "model_versions": s.get("model_versions", {}),
        "scikit_learn": details["scikit_learn"],
        "numpy": details["numpy"],
        "twin_clock": s.get("twin_clock", ""),
        "speed": s.get("speed", engine.playback.speed),
        "version": settings.version,
        "db": "ok" if db_ok else "error",
        "tick": s["tick"],
        "playing": engine.playback.playing,
        "ws_clients": manager.count,
        "uptime": uptime,
        "uptime_s": uptime,
        "calibrated": bool(s.get("calibrated", False)),
        "calibration": engine.calibration_status(),
    }
    if details["errors"]:
        payload["degraded_reasons"] = details["errors"]
    return payload


@router.get(
    "/admin/stats",
    summary="Storage, sessions, latency, and AI/ML agent status (requires judge token)",
    dependencies=[Depends(require_judge)],
)
def stats(
    engine: EngineService = Depends(get_engine),
    repo: Repository = Depends(get_repo),
    request: Request = None,
):
    agent_svc = getattr(engine.engine, "agent_service", None)
    sessions = getattr(request.app.state, "sessions", None) if request is not None else None
    return {
        "stored_states": repo.count_states(),
        "db_wal_queue": repo.db.stats(),
        "api_latency": engine.latency.summary(),
        "episode": engine.engine.episode,
        "agents_available": bool(getattr(agent_svc, "available", False)),
        "last_agent_run": getattr(agent_svc, "last_run", None),
        "active_sessions": sessions.summary() if sessions is not None else [],
    }


class EngineSwitchRequest(BaseModel):
    mode: Literal["twinforge", "fallback"]


class CalibrateRequest(BaseModel):
    rows: list[dict] | None = None
    min_samples: int = 120
    min_load_span: float = 0.08
    force: bool = False


@router.get("/calibration", summary="Current asset baseline calibration status and envelope bounds")
def get_calibration(engine: EngineService = Depends(get_engine)):
    return engine.calibration_status()


@router.post("/calibrate", summary="Validate a healthy telemetry window and calibrate the twin baseline (requires operator token)")
async def calibrate_asset(
    body: CalibrateRequest = CalibrateRequest(),
    engine: EngineService = Depends(get_engine),
    replay: ReplayService = Depends(get_replay),
    lock: asyncio.Lock = Depends(get_session_lock),
    _role: str = Depends(require_operator),
):
    async with lock:
        cal = await asyncio.to_thread(
            engine.calibrate,
            body.rows,
            min_samples=body.min_samples,
            min_load_span=body.min_load_span,
            force=body.force,
        )
    await replay.publish_current()
    return cal


@router.post("/admin/engine", summary="Switch active engine mode ('twinforge' or 'fallback') immediately (requires judge token)")
async def switch_engine(
    body: EngineSwitchRequest,
    engine: EngineService = Depends(get_engine),
    replay: ReplayService = Depends(get_replay),
    lock: asyncio.Lock = Depends(get_session_lock),
    _role: str = Depends(require_judge),
):
    async with lock:
        state = await asyncio.to_thread(engine.switch_engine, body.mode)
    await replay.publish_current()
    return {
        "ok": True,
        "engine_mode": state.get("engine_mode"),
        "is_fallback": state.get("is_fallback"),
        "forecaster_loaded": state.get("forecaster_loaded"),
        "model_versions": state.get("model_versions"),
        "tick": state.get("tick"),
    }


@router.get("/agents", summary="Live Multi-Agent Infrastructure breakdown (Diagnosis, Prediction, Simulation, Maintenance)")
def agents(engine: EngineService = Depends(get_engine)):
    agent_svc = getattr(engine.engine, "agent_service", None)
    last_run = getattr(agent_svc, "last_run", None)
    cur = engine.current()
    dx = cur.get("diagnosis")
    rec = engine.recommendation()
    rul = cur.get("rul_hours") or {}
    return {
        "available": bool(getattr(agent_svc, "available", False)),
        "mode": "multi_agent_orchestrator" if getattr(agent_svc, "available", False) else "deterministic_pipeline",
        "last_run": last_run,
        "agents": [
            {
                "name": "DiagnosisAgent",
                "role": "Fault isolation, sensor validation & causal tracing",
                "status": (last_run or {}).get("diagnosis_status", cur.get("status", "normal")),
                "summary": dx["label"] if dx else "No active fault; signals align with baseline",
                "detail": (dx or {}).get("causal_chain") or (dx or {}).get("evidence", [])[:2],
            },
            {
                "name": "PredictionAgent",
                "role": "Degradation trend, CQR RUL intervals & calibrated risk",
                "status": (last_run or {}).get("forecast_status", "degrading" if cur.get("status") != "normal" else "no_trend"),
                "summary": f"RUL {rul.get('p50', '–')} h (band {rul.get('p10', '–')}–{rul.get('p90', '–')} h), risk {round((cur.get('risk', 0) * 100), 1)}%",
                "detail": [f"Health index {round((cur.get('health_score', 1) * 100), 1)}%"],
            },
            {
                "name": "SimulationAgent",
                "role": "Load/ambient acceleration & counterfactual futures",
                "status": "ready",
                "summary": f"Load {cur.get('telemetry', {}).get('load_pct', '–')}% · Ambient {cur.get('telemetry', {}).get('ambient_temp_c', '–')} °C",
                "detail": ["Supports copy-only load, heat, degradation, sensor fault & delay levers"],
            },
            {
                "name": "MaintenanceAgent",
                "role": "Cost/downtime optimization & work-order decision",
                "status": rec.get("urgency", "normal"),
                "summary": rec.get("action", "Continue normal operation"),
                "detail": rec.get("explanation", [])[:2],
            },
        ],
    }
