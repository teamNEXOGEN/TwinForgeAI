
"""Coordinates all TwinForgeAI agents."""

class Orchestrator:

    def __init__(self, agents):
        """
        Initialize the orchestrator.

        Args:
            agents (list): List of agent instances.
        """

        self.agents = list(agents)

    def run(self, context=None):
        """
        Execute all registered agents in sequence.

        Args:
            context (dict): Shared input data.

        Returns:
            dict: Combined agent execution results.
        """

        state = dict(context or {})

        for agent in self.agents:

            result = agent.run(state)

            state[agent.name] = result

        return state