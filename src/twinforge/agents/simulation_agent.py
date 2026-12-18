"""Agent responsible for pump simulation."""

from __future__ import annotations

from ..whatif.scenario import run as run_whatif
from .base import Agent


class SimulationAgent(Agent):
    """Execute what-if degradation simulation on a copy of pump state."""

    name = "simulation"

    def run(self, context):
        """Run what-if simulation when snapshot/baseline/profile are supplied, else return existing."""
        if "snapshot" in context and "baseline" in context and "profile" in context:
            component = context.get("component", "bearing")
            pred_res = context.get("prediction", {})
            if isinstance(pred_res, dict) and "result" in pred_res:
                pred_res = pred_res["result"]
            rate = float(context.get("rate_per_h", pred_res.get("rate_per_h", 0.0)))
            changes = dict(context.get("changes", {}))
            simulation = run_whatif(
                snapshot=context["snapshot"],
                component=component,
                rate_per_h=rate,
                baseline=context["baseline"],
                profile=context["profile"],
                **changes,
            )
        else:
            simulation = context.get("simulation", {})

        return {
            "agent": self.name,
            "result": simulation,
        }
