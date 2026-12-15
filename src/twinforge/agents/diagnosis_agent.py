"""Agent responsible for pump fault diagnosis."""

from __future__ import annotations

from ..anomaly.diagnose import diagnose_fault
from .base import Agent


class DiagnosisAgent(Agent):
    """Analyze active alerts and signed z-scores to localize pump faults."""

    name = "diagnosis"

    def run(self, context):
        """Run pump fault diagnosis when raw telemetry context is supplied, else return existing."""
        if "signed_z" in context and "profile" in context:
            diagnosis = diagnose_fault(
                active_components=context.get("active_components", []),
                signed_z=context["signed_z"],
                profile=context["profile"],
                quality_flags=context.get("quality_flags"),
                spike_flags=context.get("spike_flags"),
            )
        else:
            diagnosis = context.get("diagnosis", {})

        return {
            "agent": self.name,
            "result": diagnosis,
        }
