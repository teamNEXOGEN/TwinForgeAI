"""Maintenance timing optimizer balancing risk, repair/failure cost, and downtime."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any


def optimize_maintenance_timing(
    current_index: float,
    rate_per_h: float | None,
    maintenance_cfg: Mapping[str, Any],
    horizon_h: int = 48,
    step_h: int = 1,
    downtime_planned_h: float = 4.0,
    downtime_failure_h: float = 24.0,
    unavailable_hours: Iterable[int] = (),
    rul_h: float | None = None,
    rul_reason: str | None = None,
) -> dict[str, Any]:
    """Search candidate repair hours over `0..horizon_h` to minimize expected total cost.

    Balances planned repair cost and downtime against the risk of crossing the
    functional failure limit (index >= 1.0) before repair occurs. Handles ``None``
    RUL and ``None`` degradation rate without returning synthetic schedules.
    """
    if horizon_h < 0:
        raise ValueError("horizon_h must be non-negative")
    if step_h <= 0:
        raise ValueError("step_h must be positive")

    lead_time_h = float(maintenance_cfg.get("lead_time_h", 12))
    repair_cost = float(maintenance_cfg.get("repair_cost", 5.0))
    failure_cost = float(maintenance_cfg.get("failure_cost", 50.0))
    blocked = set(int(h) for h in unavailable_hours)

    idx0 = max(0.0, float(current_index or 0.0))
    rate = max(0.0, float(rate_per_h)) if rate_per_h is not None else 0.0

    if idx0 >= 1.0:
        hours_to_limit = 0.0
    elif rul_h is not None and float(rul_h) >= 0.0 and rate <= 0.0:
        hours_to_limit = float(rul_h)
    elif rate > 0.0:
        hours_to_limit = (1.0 - idx0) / rate
    else:
        hours_to_limit = None

    if hours_to_limit is None and idx0 < 0.15:
        reason = rul_reason or "healthy"
        return {
            "optimal_repair_at_h": None,
            "hours_to_limit": None,
            "rul_h": None,
            "rul_reason": reason,
            "expected_cost": None,
            "expected_downtime_h": None,
            "downtime_avoided_h": 0.0,
            "candidates": [],
            "assumptions": [
                f"repair_cost={repair_cost}, failure_cost={failure_cost}, lead_time_h={lead_time_h}",
                f"no actionable RUL trend ({reason}); preventive repair not scheduled",
            ],
        }

    candidates: list[dict[str, Any]] = []
    for repair_h in range(0, horizon_h + 1, step_h):
        if repair_h in blocked:
            continue

        projected_idx = idx0 + rate * repair_h
        failed_before_repair = projected_idx >= 1.0

        # Smooth risk proxy approaching 1.0 as projected index nears functional limit,
        # plus penalty if scheduled earlier than practical maintenance lead time when not urgent.
        if failed_before_repair:
            fail_prob = 1.0
        else:
            fail_prob = min(1.0, max(0.0, projected_idx ** 2))

        expected_cost = repair_cost + fail_prob * failure_cost
        expected_downtime = (
            downtime_failure_h if failed_before_repair
            else downtime_planned_h + fail_prob * (downtime_failure_h - downtime_planned_h)
        )
        downtime_avoided = downtime_failure_h - expected_downtime

        candidates.append(
            {
                "repair_at_h": repair_h,
                "projected_index": round(min(projected_idx, 1.5), 4),
                "failed_before_repair": failed_before_repair,
                "failure_probability": round(fail_prob, 4),
                "expected_cost": round(expected_cost, 4),
                "expected_downtime_h": round(expected_downtime, 2),
                "downtime_avoided_h": round(downtime_avoided, 2),
                "within_lead_time": repair_h < lead_time_h,
            }
        )

    if not candidates:
        raise ValueError("no available repair hours outside unavailable_hours")

    # Prefer feasible schedules respecting lead_time unless already critical/imminent.
    if hours_to_limit is None or hours_to_limit > lead_time_h:
        feasible = [c for c in candidates if not c["within_lead_time"]] or candidates
    else:
        feasible = candidates

    best = min(
        feasible,
        key=lambda c: (c["failed_before_repair"], c["expected_cost"], c["repair_at_h"]),
    )

    return {
        "optimal_repair_at_h": best["repair_at_h"],
        "hours_to_limit": round(hours_to_limit, 2) if hours_to_limit is not None else None,
        "expected_cost": best["expected_cost"],
        "expected_downtime_h": best["expected_downtime_h"],
        "downtime_avoided_h": best["downtime_avoided_h"],
        "candidates": candidates,
        "assumptions": [
            f"repair_cost={repair_cost}, failure_cost={failure_cost}, lead_time_h={lead_time_h}",
            f"planned_downtime_h={downtime_planned_h}, failure_downtime_h={downtime_failure_h}",
            "linear continuation from current degradation rate under unchanged operating conditions",
        ],
    }
