"""What-if scenario simulation, levers, acceleration law, sensitivity, and future comparisons."""

from .acceleration import acceleration_factor, stated_assumptions
from .compare import compare_scenarios
from .levers import LEVER_BOUNDS, apply_levers_to_snapshot, validate_levers
from .scenario import (
    SENSITIVITY_AMBIENT_RATES,
    SENSITIVITY_LOAD_EXPONENTS,
    mc_failure_probability_before,
    run,
    run_sensitivity,
    sample_failure_times,
    simulate_counterfactual,
)

__all__ = [
    "LEVER_BOUNDS",
    "SENSITIVITY_AMBIENT_RATES",
    "SENSITIVITY_LOAD_EXPONENTS",
    "acceleration_factor",
    "apply_levers_to_snapshot",
    "compare_scenarios",
    "mc_failure_probability_before",
    "run",
    "run_sensitivity",
    "sample_failure_times",
    "simulate_counterfactual",
    "stated_assumptions",
    "validate_levers",
]
