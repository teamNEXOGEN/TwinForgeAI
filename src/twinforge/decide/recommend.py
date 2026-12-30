"""Transparent maintenance recommendations produced from state, forecast, and history."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from .explain import build_reasons
from .optimizer import optimize_maintenance_timing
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
    forecast_data = fc or {
        "status": "no_trend",
        "reason": "no_trend",
        "rul_h": None,
        "rul_p20_h": None,
        "rul_low_h": None,
        "rul_high_h": None,
        "risk_in_horizon": None,
    }

    reasons = build_reasons(component, state, forecast_data, profile, history=history)
    action = evaluate_action_rules(c, forecast_data, m)

    opt = optimize_maintenance_timing(
        current_index=float(c.get("index", 0.0) or 0.0),
        rate_per_h=forecast_data.get("rate_per_h"),
        maintenance_cfg=m,
        horizon_h=int(profile.get("predict", {}).get("horizon_h", 48)),
        rul_h=forecast_data.get("rul_h"),
        rul_p20_h=forecast_data.get("rul_p20_h"),
        rul_low_h=forecast_data.get("rul_low_h"),
        rul_high_h=forecast_data.get("rul_high_h"),
        risk_in_horizon=forecast_data.get("risk_in_horizon"),
        rul_reason=forecast_data.get("reason"),
    )

    decision_rul = (
        forecast_data.get("rul_p20_h")
        if forecast_data.get("rul_p20_h") is not None
        else forecast_data.get("rul_h")
    )
    result: dict[str, Any] = {
        "component": component,
        "action": action,
        "decision_rul_h": decision_rul,
        "decision_rul_quantile": "p20" if forecast_data.get("rul_p20_h") is not None else "p50",
        "reasons": reasons,
        "status": "pending_engineer_review",
        "optimal_schedule": {k: v for k, v in opt.items() if k != "candidates"},
    }

    if failure_mode is not None:
        guidance = pump_action_for_mode(failure_mode, base_action=action, component=component)
        result["failure_mode"] = failure_mode
        result["pump_guidance"] = guidance

    return result
