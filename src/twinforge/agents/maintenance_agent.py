"""Agent responsible for maintenance decisions."""

from __future__ import annotations

from ..decide.recommend import recommend
from .base import Agent


class MaintenanceAgent(Agent):
    """Generate explainable maintenance actions for pump components."""

    name = "maintenance"

    def run(self, context):
        """Run maintenance rules when snapshot and profile are supplied, else return existing."""
        if "snapshot" in context and "profile" in context:
            component = context.get("component", "bearing")
            pred_res = context.get("prediction", {})
            if isinstance(pred_res, dict) and "result" in pred_res:
                pred_res = pred_res["result"]
            diag_res = context.get("diagnosis", {})
            if isinstance(diag_res, dict) and "result" in diag_res:
                diag_res = diag_res["result"]

            maintenance = recommend(
                component=component,
                state=context["snapshot"],
                fc=pred_res or {"status": "no_trend"},
                profile=context["profile"],
                history=context.get("history", ()),
                failure_mode=diag_res.get("likely_failure_mode") if isinstance(diag_res, dict) else None,
            )
        else:
            maintenance = context.get("maintenance", {})

        return {
            "agent": self.name,
            "result": maintenance,
        }
