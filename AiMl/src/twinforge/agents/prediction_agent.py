
"""Agent responsible for predictive maintenance analysis."""

from .base import Agent

class PredictionAgent(Agent):

    name = "prediction"

    def run(self, context):
        """
        Retrieve prediction results from the shared context.
        """

        prediction = context.get("prediction", {})

        return {
            "agent": self.name,
            "result": prediction
        }