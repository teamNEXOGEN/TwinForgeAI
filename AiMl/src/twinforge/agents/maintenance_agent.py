
"""Agent responsible for maintenance decisions."""

from .base import Agent

class MaintenanceAgent(Agent):

    name = "maintenance"

    def run(self, context):
        """
        Retrieve maintenance recommendations from the shared context.
        """

        maintenance = context.get("maintenance", {})

        return {
            "agent": self.name,
            "result": maintenance
        }