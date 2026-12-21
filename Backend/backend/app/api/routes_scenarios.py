from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from ..dependencies import get_scenarios
from ..schemas.scenario import InjectRequest, InjectResponse
from ..services.scenario_service import ScenarioService

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


@router.get("", response_model=list[str], summary="Available scenarios")
def list_scenarios(
    include_extended: bool = Query(False, description="Include extended AI/ML pump fault scenarios"),
    svc: ScenarioService = Depends(get_scenarios),
):
    return svc.list(include_extended=include_extended)


@router.post("/inject", response_model=InjectResponse, summary="Inject a scenario (starts a new episode)")
async def inject(body: InjectRequest, svc: ScenarioService = Depends(get_scenarios)):
    return await svc.inject(body.scenario)
