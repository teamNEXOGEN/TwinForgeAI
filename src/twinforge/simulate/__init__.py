"""Synthetic telemetry, centrifugal pump physics, fault models, and named scenarios."""

from .faults import (
    PUMP_FAULT_MODES,
    apply_pump_fault_effects,
    degradation_curve,
    inject_sensor_disruption,
)
from .generator import DEMO_FAULTS, generate, generate_pump
from .ood_generator import OOD_REGIMES, ShiftedPumpParameters, generate_pump_ood
from .pump_model import (
    PumpParameters,
    affinity_discharge_pressure,
    affinity_flow,
    affinity_hydraulic_power_kw,
    simulate_healthy_pump_signals,
)
from .scenarios import SCENARIO_DEFINITIONS, list_scenarios, run_scenario

__all__ = [
    "DEMO_FAULTS",
    "OOD_REGIMES",
    "PUMP_FAULT_MODES",
    "PumpParameters",
    "SCENARIO_DEFINITIONS",
    "ShiftedPumpParameters",
    "affinity_discharge_pressure",
    "affinity_flow",
    "affinity_hydraulic_power_kw",
    "apply_pump_fault_effects",
    "degradation_curve",
    "generate",
    "generate_pump",
    "generate_pump_ood",
    "inject_sensor_disruption",
    "list_scenarios",
    "run_scenario",
    "simulate_healthy_pump_signals",
]
