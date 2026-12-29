
"""Base interface for all TwinForgeAI agents."""

class Agent:
    """Base class for intelligent agents."""

    name = "base"

    def run(self, context):
        """
        Execute the agent using the shared context.

        Args:
            context (dict): Information available to the agent.

        Returns:
            dict: Agent execution result.
        """
        raise NotImplementedError(
            "Every agent must implement its own run() method."
        )