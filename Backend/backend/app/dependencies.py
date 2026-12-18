"""FastAPI dependencies: services live on app.state (built once in main.lifespan)."""
from __future__ import annotations

from fastapi import Request, WebSocket

from .config import Settings
from .services.approval_service import ApprovalService
from .services.broadcast import ConnectionManager
from .services.engine_service import EngineService
from .services.replay_service import ReplayService
from .services.scenario_service import ScenarioService
from .storage.repository import Repository


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_engine(request: Request) -> EngineService:
    return request.app.state.engine


def get_replay(request: Request) -> ReplayService:
    return request.app.state.replay


def get_scenarios(request: Request) -> ScenarioService:
    return request.app.state.scenarios


def get_approvals(request: Request) -> ApprovalService:
    return request.app.state.approvals


def get_repo(request: Request) -> Repository:
    return request.app.state.repo


def get_manager(request: Request) -> ConnectionManager:
    return request.app.state.manager


def ws_engine(ws: WebSocket) -> EngineService:
    return ws.app.state.engine


def ws_manager(ws: WebSocket) -> ConnectionManager:
    return ws.app.state.manager
