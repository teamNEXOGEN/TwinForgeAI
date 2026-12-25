from __future__ import annotations

import csv
import io
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse

from ..dependencies import get_approvals, require_operator
from ..schemas.approval import ApprovalRecord, ApprovalRequest
from ..services.approval_service import ApprovalService

router = APIRouter(prefix="/approval", tags=["approval"])


@router.post("", response_model=ApprovalRecord, summary="Engineer approves, rejects or modifies recommendation (requires operator or judge token)")
async def submit(
    body: ApprovalRequest,
    svc: ApprovalService = Depends(get_approvals),
    _role: str = Depends(require_operator),
):
    return await svc.submit_async(
        body.decision,
        body.note,
        user=body.user,
        reason=body.reason or body.note,
        new_action=body.new_action,
        repair_in_hours=body.repair_in_hours,
    )


@router.get("", response_model=Optional[ApprovalRecord], summary="Latest decision for the current episode")
def latest(svc: ApprovalService = Depends(get_approvals)):
    return svc.latest()


@router.get("/audit", summary="Append-only audit export listing every engineer decision")
def audit_export(
    format: Literal["json", "csv"] = Query("json"),
    limit: int = Query(500, ge=1, le=5000),
    svc: ApprovalService = Depends(get_approvals),
):
    rows = svc.audit(limit=limit)
    if format == "csv":
        buf = io.StringIO()
        fieldnames = [
            "id", "ts", "episode", "user", "decision", "reason",
            "before_action", "after_action", "before_health", "after_health",
            "component", "work_order_id", "scheduled_for_h",
        ]
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k) for k in fieldnames})
        return PlainTextResponse(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=twinforge_approval_audit.csv"},
        )
    return rows
