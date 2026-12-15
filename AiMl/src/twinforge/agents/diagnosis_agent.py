
"""Agent responsible for pump fault diagnosis."""

from .base import Agent

class DiagnosisAgent(Agent):

    name = "diagnosis"

    def run(self, context):
        """
        Retrieve diagnostic information from the shared context.
        """

        diagnosis = context.get("diagnosis", {})

        return {
            "agent": self.name,
            "result": diagnosis
        }