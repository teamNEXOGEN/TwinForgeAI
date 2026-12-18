from __future__ import annotations

from fastapi import APIRouter, Depends

from ..dependencies import get_engine
from ..schemas.state import ComponentGraph, ComponentState, FailureMode
from ..services.engine_service import EngineService

router = APIRouter(tags=["components"])


@router.get("/components", response_model=list[ComponentState], summary="Per-component health")
def components(engine: EngineService = Depends(get_engine)):
    return engine.components()


@router.get("/graph", response_model=ComponentGraph, response_model_by_alias=True, summary="Component dependency graph")
def graph(engine: EngineService = Depends(get_engine)):
    return engine.graph()


@router.get("/failure-modes", response_model=dict[str, FailureMode], summary="Failure modes and their sensor signatures")
def failure_modes(engine: EngineService = Depends(get_engine)):
    return engine.failure_modes()
