from __future__ import annotations

from fastapi import APIRouter, Depends

from ..dependencies import get_engine
from ..schemas.state import TwinState
from ..schemas.state_v2 import TwinStateV2
from ..services.engine_service import EngineService

router = APIRouter(tags=["state"])


@router.get("/state", response_model=TwinState, summary="Current digital-twin state (v1 UI projection)")
def get_state(engine: EngineService = Depends(get_engine)):
    return engine.current()


@router.get("/v2/state", response_model=TwinStateV2, summary="Native v2 digital-twin state (uncollapsed engine output)")
def get_state_v2(engine: EngineService = Depends(get_engine)):
    return engine.current_v2()
