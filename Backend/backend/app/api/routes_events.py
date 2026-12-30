from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from ..dependencies import get_engine
from ..schemas.events import Event
from ..services.engine_service import EngineService

router = APIRouter(tags=["events"])


@router.get("/events", response_model=list[Event], summary="Event log, newest first")
def events(limit: int = Query(100, ge=1, le=500), engine: EngineService = Depends(get_engine)):
    return engine.events(limit)
