"""What-if scenario simulation, levers, acceleration law, and future comparisons."""

from .acceleration import acceleration_factor, stated_assumptions
from .compare import compare_scenarios
from .levers import LEVER_BOUNDS, apply_levers_to_snapshot, validate_levers
from .scenario import run

__all__ = [
    "LEVER_BOUNDS",
    "acceleration_factor",
    "apply_levers_to_snapshot",
    "compare_scenarios",
    "run",
    "stated_assumptions",
    "validate_levers",
]
