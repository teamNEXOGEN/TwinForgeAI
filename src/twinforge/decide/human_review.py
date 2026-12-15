"""Human-in-the-loop review workflow: approve, reject, or modify recommendations."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from .rules import VALID_ACTIONS


REVIEW_PENDING = "pending_engineer_review"
REVIEW_APPROVED = "approved"
REVIEW_REJECTED = "rejected"
REVIEW_MODIFIED = "modified"

VALID_REVIEW_STATUSES: tuple[str, ...] = (
    REVIEW_PENDING,
    REVIEW_APPROVED,
    REVIEW_REJECTED,
    REVIEW_MODIFIED,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _validate_reviewer(reviewer: str) -> str:
    cleaned = str(reviewer).strip()
    if not cleaned:
        raise ValueError("reviewer identifier must be non-empty")
    return cleaned


def approve_recommendation(
    recommendation: Mapping[str, Any],
    reviewer: str,
    notes: str = "",
) -> dict[str, Any]:
    """Approve an AI maintenance recommendation."""
    reviewer_id = _validate_reviewer(reviewer)
    updated = dict(recommendation)
    updated.setdefault("ai_action", recommendation.get("action"))
    updated["status"] = REVIEW_APPROVED
    updated["reviewed_by"] = reviewer_id
    updated["reviewed_at"] = _utc_now_iso()
    updated["review_notes"] = notes
    return updated


def reject_recommendation(
    recommendation: Mapping[str, Any],
    reviewer: str,
    reason: str = "",
) -> dict[str, Any]:
    """Reject an AI maintenance recommendation with an engineer reason."""
    reviewer_id = _validate_reviewer(reviewer)
    updated = dict(recommendation)
    updated.setdefault("ai_action", recommendation.get("action"))
    updated["status"] = REVIEW_REJECTED
    updated["reviewed_by"] = reviewer_id
    updated["reviewed_at"] = _utc_now_iso()
    updated["review_notes"] = reason
    return updated


def modify_recommendation(
    recommendation: Mapping[str, Any],
    new_action: str,
    reviewer: str,
    reason: str = "",
) -> dict[str, Any]:
    """Override an AI recommendation with an engineer-selected action."""
    reviewer_id = _validate_reviewer(reviewer)
    if new_action not in VALID_ACTIONS:
        raise ValueError(f"invalid action '{new_action}'; expected one of {VALID_ACTIONS}")
    updated = dict(recommendation)
    updated.setdefault("ai_action", recommendation.get("action"))
    updated["action"] = new_action
    updated["status"] = REVIEW_MODIFIED
    updated["reviewed_by"] = reviewer_id
    updated["reviewed_at"] = _utc_now_iso()
    updated["review_notes"] = reason
    return updated


def apply_human_review(
    recommendation: Mapping[str, Any],
    decision: str,
    reviewer: str,
    new_action: str | None = None,
    notes: str = "",
) -> dict[str, Any]:
    """Dispatch an engineer review decision ('approve', 'reject', or 'modify')."""
    normalized = decision.strip().lower()
    if normalized in ("approve", "approved"):
        return approve_recommendation(recommendation, reviewer=reviewer, notes=notes)
    if normalized in ("reject", "rejected"):
        return reject_recommendation(recommendation, reviewer=reviewer, reason=notes)
    if normalized in ("modify", "modified"):
        if not new_action:
            raise ValueError("new_action is required when modifying a recommendation")
        return modify_recommendation(
            recommendation,
            new_action=new_action,
            reviewer=reviewer,
            reason=notes,
        )
    raise ValueError(f"unsupported review decision '{decision}'")
