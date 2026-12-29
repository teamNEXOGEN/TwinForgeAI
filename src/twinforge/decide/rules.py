"""Ordered maintenance action rules evaluated from state, forecast, and costs."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


ACTION_CHECK_SENSORS = "CHECK_SENSORS"
ACTION_REDUCE_LOAD_AND_REPAIR_NOW = "REDUCE_LOAD_AND_REPAIR_NOW"
ACTION_SCHEDULE_REPAIR = "SCHEDULE_REPAIR"
ACTION_INSPECT = "INSPECT"
ACTION_CONTINUE_OPERATION = "CONTINUE_OPERATION"

VALID_ACTIONS: tuple[str, ...] = (
    ACTION_CHECK_SENSORS,
    ACTION_REDUCE_LOAD_AND_REPAIR_NOW,
    ACTION_SCHEDULE_REPAIR,
    ACTION_INSPECT,
    ACTION_CONTINUE_OPERATION,
)


def evaluate_action_rules(
    component_state: Mapping[str, Any],
    forecast: Mapping[str, Any],
    maintenance_cfg: Mapping[str, Any],
) -> str:
    """Evaluate recommended maintenance rules in strict priority order.

    Uses P20 RUL (`rul_p20_h`) as the conservative decision RUL (falling back to
    `rul_low_h` if `rul_p20_h` is omitted).

    Order (Blueprint Section 4.3 / 10.11):
    1. Unknown component data quality -> CHECK_SENSORS
    2. Index >= 1.0 or (degrading and P20 decision RUL <= lead time) -> REDUCE_LOAD_AND_REPAIR_NOW
    3. Degrading and risk * failure_cost > repair_cost -> SCHEDULE_REPAIR
    4. Active alert or degrading trend -> INSPECT
    5. Otherwise -> CONTINUE_OPERATION
    """
    if component_state.get("data_quality") == "unknown":
        return ACTION_CHECK_SENSORS

    index_val = float(component_state.get("index", 0.0) or 0.0)
    status = forecast.get("status", "no_trend")
    decision_rul = forecast.get("rul_p20_h")
    if decision_rul is None:
        decision_rul = forecast.get("rul_low_h")
    risk = forecast.get("risk_in_horizon")
    lead_time_h = float(maintenance_cfg["lead_time_h"])
    repair_cost = float(maintenance_cfg["repair_cost"])
    failure_cost = float(maintenance_cfg["failure_cost"])

    if index_val >= 1.0 or (
        status == "degrading"
        and forecast.get("rul_reliable", True) is not False
        and decision_rul is not None
        and float(decision_rul) <= lead_time_h
    ):
        return ACTION_REDUCE_LOAD_AND_REPAIR_NOW

    if (
        status == "degrading"
        and forecast.get("rul_reliable", True) is not False
        and risk is not None
        and float(risk) * failure_cost > repair_cost
    ):
        return ACTION_SCHEDULE_REPAIR

    if bool(component_state.get("alert", False)) or status == "degrading":
        return ACTION_INSPECT

    return ACTION_CONTINUE_OPERATION
