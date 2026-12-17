from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from ..dependencies import get_engine
from ..schemas.forecast import Forecast
from ..services.engine_service import EngineService

router = APIRouter(tags=["forecast"])


@router.get("/forecast", response_model=Forecast, summary="Risk and remaining-useful-life forecast with uncertainty band")
def forecast(limit: int = Query(120, ge=1, le=600), engine: EngineService = Depends(get_engine)):
    return engine.forecast(limit)
