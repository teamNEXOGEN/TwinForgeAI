"""Asset profile loading, validation, and default centrifugal water pump profile."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml


DEFAULT = Path(__file__).resolve().parents[2] / "config" / "asset_profile.yaml"

DEFAULT_PUMP_PROFILE: dict[str, Any] = {
    "asset_id": "centrifugal_pump_01",
    "asset_type": "centrifugal_water_pump",
    "sample_seconds": 60,
    "context": ["load", "ambient_temp"],
    "signals": {
        "load": {"unit": "pu", "min": 0.0, "max": 1.5},
        "ambient_temp": {"unit": "degC", "min": -10, "max": 55},
        "vibration": {"unit": "mm/s", "min": 0, "max": 40, "limit_delta": 3.0, "limit_direction": "high"},
        "bearing_temp": {"unit": "degC", "min": 0, "max": 150, "limit_delta": 15.0, "limit_direction": "high"},
        "motor_temp": {"unit": "degC", "min": 0, "max": 180, "limit_delta": 20.0, "limit_direction": "high"},
        "suction_pressure": {"unit": "bar", "min": 0, "max": 10, "limit_delta": 1.0, "limit_direction": "low"},
        "discharge_pressure": {"unit": "bar", "min": 0, "max": 25, "limit_delta": 1.8, "limit_direction": "low"},
        "flow_rate": {"unit": "m3/h", "min": 0, "max": 250, "limit_delta": 20.0, "limit_direction": "low"},
        "rpm": {"unit": "rev/min", "min": 0, "max": 3000, "limit_delta": 150.0},
        "motor_current": {"unit": "A", "min": 0, "max": 60, "limit_delta": 6.0, "limit_direction": "high"},
        "seal_leakage": {"unit": "mL/min", "min": 0, "max": 100, "limit_delta": 15.0, "limit_direction": "high"},
    },
    "components": {
        "motor": {"signals": ["motor_temp", "motor_current", "rpm"], "feeds": ["coupling"]},
        "coupling": {"signals": ["vibration", "rpm"], "feeds": ["shaft"]},
        "shaft": {"signals": ["vibration", "rpm"], "feeds": ["bearing", "impeller", "mechanical_seal"]},
        "bearing": {"signals": ["vibration", "bearing_temp"], "feeds": []},
        "impeller": {"signals": ["suction_pressure", "discharge_pressure", "flow_rate", "vibration"], "feeds": ["volute_casing", "wear_rings"]},
        "volute_casing": {"signals": ["discharge_pressure", "flow_rate"], "feeds": []},
        "wear_rings": {"signals": ["flow_rate", "discharge_pressure", "rpm"], "feeds": []},
        "mechanical_seal": {"signals": ["discharge_pressure", "flow_rate", "seal_leakage"], "feeds": []},
        "suction_line": {"signals": ["suction_pressure", "flow_rate"], "feeds": ["impeller"]},
    },
    "anomaly": {
        "method": "mahalanobis",
        "z_alert": 4.0,
        "persist": 4,
        "smooth": 10,
        "target_false_alarm_rate": 3.0e-5,
        "ewma_alpha": 0.15,
        "cusum_k": 0.75,
        "arl_target": 10000,
        "stuck_count": 8,
    },
    "predict": {"window": 240, "min_index": 0.15, "horizon_h": 24},
    "whatif": {"load_exponent": 3.0, "ambient_rate_per_degC": 0.02},
    "maintenance": {"lead_time_h": 12, "inspect_cost": 1, "repair_cost": 5, "failure_cost": 50},
}

# Retained for blueprint Section 10.2 compatibility tests.
DEFAULT_DEMO_PROFILE: dict[str, Any] = {
    "asset_id": "demo-asset",
    "sample_seconds": 60,
    "context": ["load", "ambient"],
    "signals": {
        "load": {"unit": "pu", "min": 0.0, "max": 1.5},
        "ambient": {"unit": "degC", "min": -10, "max": 55},
        "a_temp": {"unit": "degC", "min": 0, "max": 150, "limit_delta": 15.0},
        "a_vib": {"unit": "mm/s", "min": 0, "max": 40, "limit_delta": 3.0},
        "b_pressure": {"unit": "bar", "min": 0, "max": 20, "limit_delta": 1.5},
        "b_temp": {"unit": "degC", "min": 0, "max": 150, "limit_delta": 12.0},
    },
    "components": {
        "comp_a": {"signals": ["a_temp", "a_vib"], "feeds": ["comp_b"]},
        "comp_b": {"signals": ["b_pressure", "b_temp"], "feeds": []},
    },
    "anomaly": {
        "method": "mahalanobis",
        "z_alert": 4.0,
        "persist": 4,
        "smooth": 10,
        "target_false_alarm_rate": 3.0e-5,
        "ewma_alpha": 0.15,
        "cusum_k": 0.75,
        "arl_target": 10000,
        "stuck_count": 8,
    },
    "predict": {"window": 240, "min_index": 0.15, "horizon_h": 24},
    "whatif": {"load_exponent": 3.0, "ambient_rate_per_degC": 0.02},
    "maintenance": {"lead_time_h": 12, "inspect_cost": 1, "repair_cost": 5, "failure_cost": 50},
}


def validate_profile(profile: Mapping[str, Any]) -> dict[str, Any]:
    """Validate required profile structure, component signals, and feed targets."""
    required = {"asset_id", "sample_seconds", "context", "signals", "components"}
    missing_keys = required - set(profile.keys())
    if missing_keys:
        raise ValueError(f"Profile missing required keys: {sorted(missing_keys)}")

    signals = set(profile["signals"])
    components = profile["components"]
    for name, comp in components.items():
        missing_sigs = set(comp.get("signals", [])) - signals
        if missing_sigs:
            raise ValueError(f"{name} uses unknown signals: {sorted(missing_sigs)}")
        missing_feeds = set(comp.get("feeds", [])) - set(components)
        if missing_feeds:
            raise ValueError(f"{name} feeds unknown components: {sorted(missing_feeds)}")

    return dict(profile)


def load_profile(path: Path | str = DEFAULT) -> dict[str, Any]:
    """Load and validate an asset profile YAML (defaulting to centrifugal water pump)."""
    cfg_path = Path(path)
    text = cfg_path.read_text(encoding="utf-8") if cfg_path.exists() else ""
    if not text.strip():
        if cfg_path.resolve() == DEFAULT.resolve():
            return deepcopy(DEFAULT_PUMP_PROFILE)
        raise ValueError(f"Asset profile file '{cfg_path}' is empty or missing")

    loaded = yaml.safe_load(text)
    if not isinstance(loaded, Mapping):
        raise ValueError(f"Asset profile '{cfg_path}' must parse to a mapping")
    return validate_profile(loaded)


def health_signals(profile: Mapping[str, Any]) -> list[str]:
    """Return all profiled signal names excluding operating context columns."""
    context = set(profile.get("context", []))
    return [s for s in profile["signals"] if s not in context]
