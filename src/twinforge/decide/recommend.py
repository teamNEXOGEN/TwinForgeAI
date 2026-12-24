"""Transparent maintenance recommendations produced from state, forecast, and history."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from .explain import build_reasons
from .pump_actions import pump_action_for_mode
from .rules import evaluate_action_rules


def recommend(
    component: str,
    state: Mapping[str, Any],
    fc: Mapping[str, Any] | None,
    profile: Mapping[str, Any],
    history: Iterable[Mapping[str, Any]] = (),
    failure_mode: str | None = None,
) -> dict[str, Any]:
    """Generate an explainable maintenance recommendation awaiting engineer review."""
    m = profile["maintenance"]
    c = state["components"][component]
    forecast_data = fc or {"status": "no_trend", "reason": "no_trend", "rul_h": None, "rul_low_h": None, "rul_high_h": None, "risk_in_horizon": None}

    reasons = build_reasons(component, state, forecast_data, profile, history=history)
    action = evaluate_action_rules(c, forecast_data, m)

    result: dict[str, Any] = {
        "component": component,
        "action": action,
        "reasons": reasons,
        "status": "pending_engineer_review",
    }

    if failure_mode is not None:
        guidance = pump_action_for_mode(failure_mode, base_action=action, component=component)
        result["failure_mode"] = failure_mode
        result["pump_guidance"] = guidance

    return result
