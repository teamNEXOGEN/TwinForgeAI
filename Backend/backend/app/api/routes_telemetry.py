from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from ..dependencies import get_engine
from ..schemas.state import TwinState
from ..schemas.telemetry import TelemetryReading
from ..services.engine_service import EngineService

router = APIRouter(tags=["telemetry"])


@router.get("/telemetry", response_model=list[TwinState], summary="Recent twin states (history)")
def history(limit: int = Query(120, ge=1, le=600), engine: EngineService = Depends(get_engine)):
    return engine.history(limit)


@router.post("/telemetry", response_model=TwinState, summary="Ingest one external multi-sensor reading",
             description="Runs the reading through the same pipeline as the simulator (quality flags, load-conditioned baseline, "
                         "diagnosis, RUL). A sensor set to null counts as a dropout. Pause the simulator first when streaming a replay.")
def ingest(reading: TelemetryReading, engine: EngineService = Depends(get_engine)):
    return engine.ingest(reading.model_dump())
