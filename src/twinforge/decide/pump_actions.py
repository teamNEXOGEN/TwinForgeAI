"""Pump-specific maintenance actions and guidance per failure mode."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


PUMP_FAILURE_ACTIONS: dict[str, dict[str, Any]] = {
    "bearing_wear": {
        "component": "bearing",
        "inspection_steps": [
            "Inspect bearing lubrication quality and oil/grease level.",
            "Check shaft alignment and bearing housing vibration spectrum.",
            "Schedule bearing replacement before vibration/temperature reaches functional limit.",
        ],
        "operational_mitigation": "Reduce pump speed or load to slow bearing wear progression.",
    },
    "cavitation": {
        "component": "impeller",
        "inspection_steps": [
            "Inspect suction line and strainer for partial blockage or closed suction valve.",
            "Verify Net Positive Suction Head (NPSH) margin and suction tank level.",
            "Inspect impeller vanes for pitting or erosion.",
        ],
        "operational_mitigation": "Throttle discharge slightly or reduce flow demand to restore suction pressure.",
    },
    "overheating": {
        "component": "motor",
        "inspection_steps": [
            "Inspect motor cooling fan, air vents, and ambient ventilation.",
            "Check motor phase currents, terminal connections, and winding insulation.",
            "Verify pump is not operating against excessive head or mechanical binding.",
        ],
        "operational_mitigation": "Derate motor load and monitor motor current and winding temperature.",
    },
    "seal_leakage": {
        "component": "mechanical_seal",
        "inspection_steps": [
            "Inspect mechanical seal faces, elastomer rings, and seal flush/cooling line.",
            "Verify seal chamber pressure and check for shaft runout.",
            "Contain leakage and schedule mechanical seal replacement.",
        ],
        "operational_mitigation": "Isolate or switch to standby pump if leakage rate exceeds safe threshold.",
    },
    "sensor_fault": {
        "component": None,
        "inspection_steps": [
            "Verify sensor wiring, power supply, and signal transmitter calibration.",
            "Cross-check suspect channel against physically coupled pump signals.",
        ],
        "operational_mitigation": "Do not execute intrusive pump maintenance until sensor health is confirmed.",
    },
}


def pump_action_for_mode(
    failure_mode: str | None,
    base_action: str,
    component: str | None = None,
) -> dict[str, Any]:
    """Return pump-specific operational and inspection guidance for a likely failure mode."""
    if not failure_mode or failure_mode not in PUMP_FAILURE_ACTIONS:
        return {
            "failure_mode": failure_mode,
            "component": component,
            "base_action": base_action,
            "inspection_steps": [
                f"Perform standard visual and telemetry inspection on {component or 'pump asset'}."
            ],
            "operational_mitigation": "Follow standard operating envelope until root source is verified.",
        }

    spec = PUMP_FAILURE_ACTIONS[failure_mode]
    return {
        "failure_mode": failure_mode,
        "component": component or spec["component"],
        "base_action": base_action,
        "inspection_steps": list(spec["inspection_steps"]),
        "operational_mitigation": spec["operational_mitigation"],
    }
