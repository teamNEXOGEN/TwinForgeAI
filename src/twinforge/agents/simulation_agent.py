
"""Agent responsible for pump simulation."""

from .base import Agent

class SimulationAgent(Agent):

    name = "simulation"

    def run(self, context):
        """
        Retrieve simulation results from the shared context.
        """

        simulation = context.get("simulation", {})

        return {
            "agent": self.name,
            "result": simulation
        }