from __future__ import annotations

import csv
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Query

from ..core.errors import NotFoundError
from ..dependencies import get_engine, get_repo
from ..schemas.maintenance import WorkOrder, WorkOrderCreate, WorkOrderStatus, WorkOrderUpdate
from ..services.engine_service import EngineService
from ..storage.repository import Repository

router = APIRouter(tags=["maintenance"])


def _repo_root() -> Path:
    here = Path(__file__).resolve()
    for p in here.parents:
        if (p / "data" / "maintenance_history.csv").is_file():
            return p
    return here.parents[3]


@router.get("/maintenance/history", summary="List historical service records from data/maintenance_history.csv")
def maintenance_history():
    path = _repo_root() / "data" / "maintenance_history.csv"
    if not path.is_file():
        return []
    with path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


@router.get("/maintenance", response_model=list[WorkOrder], summary="List work orders")
def list_orders(status: Optional[WorkOrderStatus] = Query(None), repo: Repository = Depends(get_repo)):
    return [o.__dict__ for o in repo.list_work_orders(status)]


@router.post("/maintenance", response_model=WorkOrder, status_code=201, summary="Create a work order")
def create_order(body: WorkOrderCreate, repo: Repository = Depends(get_repo)):
    wo = repo.add_work_order(body.component, body.action, body.priority, body.due_in_hours, body.note)
    repo.add_event("info", f"Work order #{wo.id} created: {wo.action}")
    return wo.__dict__


@router.post("/maintenance/from-recommendation", response_model=WorkOrder, status_code=201, summary="Create a work order from the current recommendation")
def from_recommendation(engine: EngineService = Depends(get_engine)):
    return engine.maintenance_from_recommendation().__dict__


@router.patch("/maintenance/{order_id}", response_model=WorkOrder, summary="Update a work order's status or note")
def update_order(order_id: int, body: WorkOrderUpdate, repo: Repository = Depends(get_repo)):
    wo = repo.update_work_order(order_id, body.status, body.note)
    if wo is None:
        raise NotFoundError(f"work order {order_id} not found")
    if body.status:
        repo.add_event("info", f"Work order #{wo.id} is now {wo.status}")
    return wo.__dict__
