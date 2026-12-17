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
    "suction_blockage": {
        "component": "suction_line",
        "inspection_steps": [
            "Inspect suction strainer, foot valve, and suction piping for debris or air ingress.",
            "Check suction isolation valve position and differential pressure across suction filter.",
            "Flush or clean suction strainer before restarting full-load pumping.",
        ],
        "operational_mitigation": "Throttle discharge or reduce pump speed to prevent secondary cavitation.",
    },
    "shaft_misalignment": {
        "component": "shaft",
        "inspection_steps": [
            "Perform laser shaft alignment check between motor and pump shafts.",
            "Inspect shaft runout, keyways, and foundation/baseplate bolts for soft foot.",
            "Realign drive train and verify vibration drops within ISO 20816-3 Zone A/B.",
        ],
        "operational_mitigation": "Reduce operating speed/load and schedule prompt shaft realignment.",
    },
    "coupling_looseness": {
        "component": "coupling",
        "inspection_steps": [
            "Inspect flexible coupling elastomer insert, hubs, set screws, and torque fasteners.",
            "Check for coupling wear debris and torsional backlash.",
            "Tighten or replace worn coupling elements and verify dynamic balance.",
        ],
        "operational_mitigation": "Avoid rapid load transients and schedule coupling inspection at next stop.",
    },
    "volute_erosion": {
        "component": "volute_casing",
        "inspection_steps": [
            "Measure volute casing wall thickness and inspect cutwater/tongue for slurry or cavitation erosion.",
            "Check head-flow curve against OEM pump performance curve.",
            "Plan casing weld buildup, epoxy coating, or volute refurbishment.",
        ],
        "operational_mitigation": "Adjust operating point closer to BEP (Best Efficiency Point) to minimize recirculation wear.",
    },
    "wear_ring_clearance": {
        "component": "wear_rings",
        "inspection_steps": [
            "Measure radial clearance between impeller wear rings and casing rings.",
            "Inspect rings for abrasive scoring or uneven wear from shaft deflection.",
            "Replace worn wear rings to restore volumetric efficiency and discharge head.",
        ],
        "operational_mitigation": "Monitor discharge flow deficit and schedule wear-ring replacement during planned outage.",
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
