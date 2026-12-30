"""Agent responsible for predictive maintenance analysis."""

from __future__ import annotations

from ..predict.trend import forecast as forecast_trend
from .base import Agent


class PredictionAgent(Agent):
    """Forecast RUL and failure risk for a pump component."""

    name = "prediction"

    def run(self, context):
        """Compute trend forecast when `index_series` and `profile` are supplied, else return existing."""
        if "index_series" in context and "profile" in context:
            prediction = forecast_trend(
                context["index_series"],
                context["profile"],
            )
        else:
            prediction = context.get("prediction", {})

        return {
            "agent": self.name,
            "result": prediction,
        }
