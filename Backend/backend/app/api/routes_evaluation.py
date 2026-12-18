from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from ..dependencies import get_engine
from ..schemas.metrics import RulVsTruth
from ..services.engine_service import EngineService

router = APIRouter(prefix="/evaluation", tags=["evaluation"])


@router.get("/rul-vs-truth", response_model=RulVsTruth, summary="Predicted RUL vs simulator ground truth (evaluation only)")
def rul_vs_truth(limit: int = Query(300, ge=1, le=5000), engine: EngineService = Depends(get_engine)):
    return engine.rul_vs_truth(limit)
