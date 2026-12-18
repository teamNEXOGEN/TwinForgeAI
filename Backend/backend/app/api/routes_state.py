from __future__ import annotations

from fastapi import APIRouter, Depends

from ..dependencies import get_engine
from ..schemas.state import TwinState
from ..services.engine_service import EngineService

router = APIRouter(tags=["state"])


@router.get("/state", response_model=TwinState, summary="Current digital-twin state")
def get_state(engine: EngineService = Depends(get_engine)):
    return engine.current()
