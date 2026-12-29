from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, Query

from ..dependencies import get_engine, get_session_lock
from ..schemas.state import TwinState
from ..schemas.telemetry import TelemetryReading
from ..services.engine_service import EngineService

router = APIRouter(tags=["telemetry"])


@router.get("/telemetry", response_model=list[TwinState], summary="Recent twin states (history)")
def history(limit: int = Query(120, ge=1, le=600), engine: EngineService = Depends(get_engine)):
    return engine.history(limit)


@router.post("/telemetry", response_model=TwinState, summary="Ingest one external multi-sensor reading",
             description="Runs the reading through the same pipeline as the simulator (quality flags, load-conditioned baseline, "
                         "diagnosis, RUL). Absent or null sensors are marked missing/dropout rather than fabricated. Pause the simulator first when streaming a replay.")
async def ingest(
    reading: TelemetryReading,
    engine: EngineService = Depends(get_engine),
    lock: asyncio.Lock = Depends(get_session_lock),
):
    async with lock:
        return await asyncio.to_thread(engine.ingest, reading.model_dump())
