"""Centrifugal water pump component definitions and per-component runtime state."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass
class ComponentState:
    """Live health, degradation index, anomaly score, alert, role, and quality for one part."""

    health: float = 100.0
    index: float = 0.0
    anomaly_score: float = 0.0
    alert: bool = False
    data_quality: str = "ok"  # ok | reduced | unknown
    role: str = "healthy"  # primary | secondary | healthy
    role_reason: str | None = None


PUMP_COMPONENT_SPECS: dict[str, dict[str, Any]] = {
    "motor": {
        "role": "Drives the pump",
        "signals": ["motor_temp", "motor_current", "rpm"],
        "typical_failure": "overheating",
    },
    "coupling": {
        "role": "Joins motor shaft to pump shaft",
        "signals": ["vibration", "rpm"],
        "typical_failure": "misalignment, looseness",
    },
    "shaft": {
        "role": "Carries torque from motor to impeller",
        "signals": ["vibration", "rpm"],
        "typical_failure": "misalignment, imbalance",
    },
    "bearing": {
        "role": "Supports the rotating shaft",
        "signals": ["vibration", "bearing_temp"],
        "typical_failure": "bearing_wear",
    },
    "impeller": {
        "role": "Adds energy to the water",
        "signals": ["suction_pressure", "discharge_pressure", "flow_rate", "vibration"],
        "typical_failure": "cavitation",
    },
    "mechanical_seal": {
        "role": "Stops water leaking along the shaft",
        "signals": ["discharge_pressure", "flow_rate", "seal_leakage"],
        "typical_failure": "seal_leakage",
    },
    "volute_casing": {
        "role": "Collects and guides the flow",
        "signals": ["discharge_pressure", "flow_rate"],
        "typical_failure": "erosion, blockage",
    },
    "wear_rings": {
        "role": "Seal between impeller and casing",
        "signals": ["flow_rate", "discharge_pressure", "rpm"],
        "typical_failure": "clearance_wear",
    },
    "suction_line": {
        "role": "Feeds water to the impeller",
        "signals": ["suction_pressure", "flow_rate"],
        "typical_failure": "blockage",
    },
}


def create_pump_components(
    profile: Mapping[str, Any] | None = None,
) -> dict[str, ComponentState]:
    """Instantiate initial healthy ComponentState objects from profile or pump defaults."""
    names = list(profile["components"].keys()) if profile and "components" in profile else list(PUMP_COMPONENT_SPECS.keys())
    return {name: ComponentState() for name in names}


def overall_asset_health(components: Mapping[str, ComponentState | Mapping[str, Any]]) -> float:
    """Derive overall asset health as the minimum health across all components."""
    if not components:
        return 100.0
    healths = [
        float(c["health"] if isinstance(c, Mapping) else c.health)
        for c in components.values()
    ]
    return round(min(healths), 1)
