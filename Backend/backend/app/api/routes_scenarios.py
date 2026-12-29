from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from ..dependencies import get_scenarios, require_operator
from ..schemas.scenario import InjectRequest, InjectResponse, ScenarioMetadata
from ..services.scenario_service import ScenarioService

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


@router.get("", response_model=list[str], summary="Available scenarios loaded from AI/ML config/scenarios/*.yaml")
def list_scenarios(
    include_extended: bool = Query(True, description="Include extended AI/ML faults, multi_fault, weather and replay scenarios"),
    svc: ScenarioService = Depends(get_scenarios),
):
    return svc.list(include_extended=include_extended)


@router.get("/metadata", response_model=list[ScenarioMetadata], summary="Scenario catalog with fault type, expected component, and lead time metadata")
def list_scenario_metadata(
    include_extended: bool = Query(True, description="Include extended AI/ML scenarios"),
    svc: ScenarioService = Depends(get_scenarios),
):
    return svc.metadata(include_extended=include_extended)


@router.post("/inject", response_model=InjectResponse, summary="Inject a scenario (requires operator or judge bearer token)")
async def inject(
    body: InjectRequest,
    svc: ScenarioService = Depends(get_scenarios),
    _role: str = Depends(require_operator),
):
    return await svc.inject(
        body.scenario,
        severity=body.severity,
        onset_offset_h=body.onset_offset_h,
        seed=body.seed,
    )
