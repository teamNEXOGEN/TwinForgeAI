"""Named synthetic scenarios matching config/scenarios/*.yaml for replay and testing."""

from __future__ import annotations

from typing import Any

import pandas as pd

from .faults import inject_sensor_disruption
from .generator import generate_pump


SCENARIO_DEFINITIONS: dict[str, dict[str, Any]] = {
    "normal_operation": {
        "description": "A1 baseline with normal daily load and ambient temperature cycles.",
        "fault": None,
        "load_mean": 0.75,
    },
    "high_load_normal": {
        "description": "Heavy operating load (1.20 pu mean) without any component degradation.",
        "fault": None,
        "load_mean": 1.20,
        "load_amp": 0.15,
    },
    "bearing_wear": {
        "description": "A2 progressive bearing wear: vibration and bearing temperature rise.",
        "fault": "bearing_wear",
        "shape": "power",
    },
    "cavitation": {
        "description": "A2 impeller cavitation: suction pressure drops, vibration rises, flow/head destabilize.",
        "fault": "cavitation",
        "shape": "power",
    },
    "overheating": {
        "description": "A2 motor overheating: motor temperature and current rise beyond load expectation.",
        "fault": "overheating",
        "shape": "load_driven",
    },
    "seal_leakage": {
        "description": "A2 mechanical seal leakage: seal leakage rises, discharge pressure and flow drop.",
        "fault": "seal_leakage",
        "shape": "linear",
    },
    "suction_blockage": {
        "description": "Suction line/strainer blockage causing suction pressure drop and secondary cavitation.",
        "fault": "suction_blockage",
        "shape": "power",
    },
    "shaft_misalignment": {
        "description": "Pump shaft misalignment raising vibration and disturbing RPM.",
        "fault": "shaft_misalignment",
        "shape": "power",
    },
    "coupling_looseness": {
        "description": "Coupling looseness raising vibration with RPM jitter.",
        "fault": "coupling_looseness",
        "shape": "power",
    },
    "volute_erosion": {
        "description": "Volute casing erosion reducing discharge pressure and flow rate.",
        "fault": "volute_erosion",
        "shape": "linear",
    },
    "wear_ring_clearance": {
        "description": "Wear ring clearance loss reducing flow and discharge pressure at steady RPM.",
        "fault": "wear_ring_clearance",
        "shape": "linear",
    },
    "sudden_fault": {
        "description": "Stress test S1: sudden offset on bearing followed by slow drift.",
        "fault": "bearing_wear",
        "shape": "step",
    },
    "multi_fault": {
        "description": "Concurrent bearing wear and motor overheating.",
        "fault": ["bearing_wear", "overheating"],
        "shape": "power",
    },
    "sensor_stuck": {
        "description": "Healthy pump with stuck vibration sensor channel.",
        "fault": None,
        "disruption": {"kind": "stuck", "signal": "vibration"},
    },
    "sensor_dropout": {
        "description": "Healthy pump with missing sensor dropout on bearing temperature.",
        "fault": None,
        "disruption": {"kind": "dropout", "signal": "bearing_temp"},
    },
    "sensor_drift": {
        "description": "Healthy pump with isolated single-channel sensor drift on bearing temperature.",
        "fault": None,
        "disruption": {"kind": "drift", "signal": "bearing_temp", "drift_total": 18.0},
    },
    "extreme_weather": {
        "description": "Healthy pump operating under elevated ambient heat wave (+14 degC).",
        "fault": None,
        "ambient_mean": 42.0,
    },
    "historical_failure_replay": {
        "description": "Historical bearing failure sequence for digital twin replay verification.",
        "fault": "bearing_wear",
        "shape": "load_driven",
    },
}

WHATIF_PRESETS: dict[str, dict[str, Any]] = {
    "whatif_load_increase": {"load_factor": 1.3},
    "whatif_temperature_rise": {"ambient_delta": 12.0},
    "whatif_component_degradation": {"extra_damage": 0.25},
    "whatif_combined": {"load_factor": 1.3, "ambient_delta": 10.0, "extra_damage": 0.2},
    "whatif_delayed_maintenance": {"ambient_delta": 8.0, "repair_at_h": 36},
}


def list_scenarios() -> list[dict[str, str]]:
    """Return available scenario names and descriptions."""
    return [
        {"name": name, "description": spec["description"]}
        for name, spec in SCENARIO_DEFINITIONS.items()
    ]


def run_scenario(
    name: str,
    hours: float = 72,
    seed: int = 0,
    onset_h: float | None = None,
    fail_h: float | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate (telemetry, truth) for a named pump scenario from SCENARIO_DEFINITIONS."""
    if name not in SCENARIO_DEFINITIONS:
        raise ValueError(
            f"Unknown scenario '{name}'; available: {sorted(SCENARIO_DEFINITIONS)}"
        )

    spec = SCENARIO_DEFINITIONS[name]
    df, truth = generate_pump(
        hours=hours,
        seed=seed,
        fault=spec.get("fault"),
        onset_h=onset_h,
        fail_h=fail_h,
        load_mean=float(spec.get("load_mean", 0.75)),
        load_amp=float(spec.get("load_amp", 0.30)),
        ambient_mean=float(spec.get("ambient_mean", 28.0)),
        shape=str(spec.get("shape", "power")),
    )

    disruption = spec.get("disruption")
    if disruption:
        start_idx = int(len(df) * 0.4)
        df, _ = inject_sensor_disruption(
            df,
            kind=disruption["kind"],
            signal=disruption["signal"],
            start_idx=start_idx,
            drift_total=float(disruption.get("drift_total", 15.0)),
        )

    return df, truth
