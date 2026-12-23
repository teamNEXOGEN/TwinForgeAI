"""TwinForgeAI API entry point.

Run from the repository root:   uvicorn app.main:app --app-dir backend --port 8000
"""
from __future__ import annotations

from contextlib import asynccontextmanager
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .api import (routes_admin, routes_approval, routes_components, routes_evaluation, routes_events, routes_forecast, routes_maintenance,
                  routes_metrics, routes_recommendation, routes_replay, routes_scenarios, routes_state, routes_telemetry, routes_whatif, ws_state)
from .config import Settings, load_settings
from .core.errors import register_error_handlers
from .core.logging import get_logger, setup_logging
from .core.middleware import LatencyTracker, TimingMiddleware
from .services.approval_service import ApprovalService
from .services.broadcast import ConnectionManager
from .services.engine_service import EngineService
from .services.replay_service import ReplayService
from .services.scenario_service import ScenarioService
from .storage.db import Database
from .storage.repository import Repository

log = get_logger("main")

API_ROUTERS = (routes_state, routes_telemetry, routes_components, routes_forecast, routes_recommendation, routes_whatif, routes_maintenance,
               routes_events, routes_metrics, routes_evaluation, routes_scenarios, routes_replay, routes_approval, routes_admin)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    setup_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db = Database(settings.db_file)
        repo = Repository(db)
        latency = app.state.latency
        manager = ConnectionManager()
        engine = EngineService(settings, repo, latency)
        report = engine.run_startup_self_test()
        if settings.engine == "twinforge" and not report["ok"]:
            allow_degraded = bool(
                settings.allow_degraded
                or os.environ.get("ALLOW_DEGRADED", "").lower() in ("1", "true", "yes")
            )
            err_msg = "; ".join(report["errors"]) or "required model missing or failed self-test"
            if not allow_degraded:
                log.critical("Startup aborted: %s", err_msg)
                db.close()
                raise RuntimeError(f"Model self-test failed: {err_msg}. Set ALLOW_DEGRADED=1 to start degraded.")
            log.error("Model self-test failed (%s); continuing in degraded mode (ALLOW_DEGRADED=1)", err_msg)
            engine.repo.add_event("warning", f"Started in degraded mode: {err_msg}")
        engine.repo.add_event("info", f"Backend started (engine: {settings.engine}, seed {settings.seed})")
        replay = ReplayService(engine, manager, settings)
        app.state.repo, app.state.manager, app.state.engine, app.state.replay = repo, manager, engine, replay
        app.state.scenarios, app.state.approvals = ScenarioService(engine, replay), ApprovalService(engine)
        replay.start()  # the loop idles while paused; autostart only sets the initial playing flag
        log.info("TwinForgeAI backend ready (autostart=%s, db=%s)", settings.autostart, db.path)
        try:
            yield
        finally:
            await replay.stop()
            db.close()

    app = FastAPI(title=settings.app_name, version=__version__, lifespan=lifespan,
                  description="Digital twin API for a centrifugal water pump: live state, diagnosis, RUL forecast, what-if and maintenance decisions.")
    app.state.settings = settings
    app.state.latency = LatencyTracker()
    app.add_middleware(TimingMiddleware, tracker=app.state.latency)
    if settings.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])
    register_error_handlers(app)
    for module in API_ROUTERS:
        app.include_router(module.router, prefix="/api")
    app.include_router(ws_state.router)

    @app.get("/", include_in_schema=False)
    def root():
        return {"name": settings.app_name, "version": __version__, "docs": "/docs", "health": "/api/health"}

    return app


app = create_app()
