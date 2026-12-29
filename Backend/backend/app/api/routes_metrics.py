from __future__ import annotations

from fastapi import APIRouter, Depends

from ..dependencies import get_engine
from ..schemas.metrics import Metrics
from ..services.engine_service import EngineService

router = APIRouter(tags=["metrics"])


@router.get("/metrics", response_model=Metrics, summary="Measured performance of the current run")
def metrics(engine: EngineService = Depends(get_engine)):
    return engine.metrics()
