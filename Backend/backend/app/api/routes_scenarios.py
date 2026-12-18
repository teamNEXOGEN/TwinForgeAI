from __future__ import annotations

from fastapi import APIRouter, Depends

from ..dependencies import get_scenarios
from ..schemas.scenario import InjectRequest, InjectResponse
from ..services.scenario_service import ScenarioService

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


@router.get("", response_model=list[str], summary="Available scenarios")
def list_scenarios(svc: ScenarioService = Depends(get_scenarios)):
    return svc.list()


@router.post("/inject", response_model=InjectResponse, summary="Inject a scenario (starts a new episode)")
async def inject(body: InjectRequest, svc: ScenarioService = Depends(get_scenarios)):
    return await svc.inject(body.scenario)
