from __future__ import annotations

from fastapi import APIRouter, Depends

from ..dependencies import get_engine
from ..schemas.recommendation import Recommendation
from ..services.engine_service import EngineService

router = APIRouter(tags=["recommendation"])


@router.get("/recommendation", response_model=Recommendation, summary="Recommended action with explanation")
def recommendation(engine: EngineService = Depends(get_engine)):
    return engine.recommendation()
