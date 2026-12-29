"""Single canonical action and deadline resolver for recommendations and what-if outputs."""

from __future__ import annotations

import math
from typing import Any


DEFAULT_SAFETY_MARGIN_H = 4.0


def _finite_or_none(val: Any) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def format_deadline_hours(hours: float) -> str:
    """Format a positive numeric deadline consistently across API text and UI badges."""
    val = float(hours)
    if abs(val - round(val)) < 1e-6:
        return f"{int(round(val))}h"
    return f"{val:.1f}h"


def resolve_action_and_deadline(
    component_status: str,
    rul_low_h: float | None,
    failure_risk: float | None,
    optimal_repair_at_h: float | None,
    *,
    component: str = "pump",
    safety_margin_h: float = DEFAULT_SAFETY_MARGIN_H,
    warning_risk: float = 0.30,
    critical_risk: float = 0.70,
    sensor_fault: bool = False,
    sensor_label: str | None = None,
) -> dict[str, Any]:
    """Compute a consistent maintenance action and repair deadline from state, RUL, risk, and optimizer.

    Rules:
    - Sensor faults / unknown telemetry never fabricate asset repair deadlines (`inspect` only).
    - Normal status below warning risk returns `Continue normal operation` with `deadline_hours=None`.
    - When intervention is needed and `rul_low_h` is unavailable (`None`), return `inspect` with
      no invented hours (`deadline_hours=None`).
    - When `rul_low_h` is available:
      `deadline <= min(rul_low_h - safety_margin_h, optimal_repair_at_h)`.
    - If `component_status` / `failure_risk` is critical or the bounded deadline is `<= 0`, return `act now`
      (`deadline_hours=0.0`).
    """
    status = str(component_status or "normal").strip().lower()
    if status == "healthy":
        status = "normal"
    elif status == "alert":
        status = "warning"
    elif status == "tripped":
        status = "critical"

    target = str(component or "pump").strip() or "pump"
    rul_lo = _finite_or_none(rul_low_h)
    risk = _finite_or_none(failure_risk)
    opt_h = _finite_or_none(optimal_repair_at_h)
    margin = max(0.0, float(safety_margin_h))

    if sensor_fault or status in ("sensor_fault", "unknown"):
        if sensor_label:
            action = f"Inspect and recalibrate: {sensor_label} (pump hardware healthy)"
        else:
            action = f"Inspect {target} sensors"
        return {
            "action": action,
            "deadline_hours": None,
            "urgency": "warning",
            "act_now": False,
            "rul_available": False,
        }

    is_crit = status == "critical" or (risk is not None and risk >= float(critical_risk))
    is_warn = status == "warning" or (risk is not None and risk >= float(warning_risk))

    if not is_crit and not is_warn:
        return {
            "action": "Continue normal operation",
            "deadline_hours": None,
            "urgency": "normal",
            "act_now": False,
            "rul_available": rul_lo is not None,
        }

    urgency = "critical" if is_crit else "warning"

    if rul_lo is None:
        action = f"Inspect {target} immediately" if is_crit else f"Inspect {target}"
        return {
            "action": action,
            "deadline_hours": None,
            "urgency": urgency,
            "act_now": is_crit,
            "rul_available": False,
        }

    bound = rul_lo - margin
    if opt_h is not None:
        bound = min(bound, max(0.0, opt_h))

    if is_crit or bound <= 0.0:
        return {
            "action": f"Act now — schedule {target} replacement immediately",
            "deadline_hours": 0.0,
            "urgency": urgency,
            "act_now": True,
            "rul_available": True,
        }

    if bound >= 1.0:
        deadline = float(int(math.floor(bound)))
    else:
        deadline = round(math.floor(bound * 10.0) / 10.0, 1)

    if deadline <= 0.0:
        return {
            "action": f"Act now — schedule {target} replacement immediately",
            "deadline_hours": 0.0,
            "urgency": urgency,
            "act_now": True,
            "rul_available": True,
        }

    return {
        "action": f"Schedule {target} maintenance within {format_deadline_hours(deadline)}",
        "deadline_hours": deadline,
        "urgency": urgency,
        "act_now": False,
        "rul_available": True,
    }
