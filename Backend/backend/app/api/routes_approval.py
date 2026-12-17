from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends

from ..dependencies import get_approvals
from ..schemas.approval import ApprovalRecord, ApprovalRequest
from ..services.approval_service import ApprovalService

router = APIRouter(prefix="/approval", tags=["approval"])


@router.post("", response_model=ApprovalRecord, summary="Engineer approves, rejects or modifies the recommendation")
def submit(body: ApprovalRequest, svc: ApprovalService = Depends(get_approvals)):
    return svc.submit(body.decision, body.note)


@router.get("", response_model=Optional[ApprovalRecord], summary="Latest decision for the current episode")
def latest(svc: ApprovalService = Depends(get_approvals)):
    return svc.latest()
