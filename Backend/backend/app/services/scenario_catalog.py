"""Data-driven scenario catalog loader reading AI/ML configs from config/scenarios/*.yaml."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import yaml

CORE_SCENARIOS: tuple[str, ...] = (
    "normal_operation",
    "high_load_normal",
    "bearing_wear",
    "cavitation",
    "overheating",
    "seal_leakage",
    "sensor_stuck",
    "sensor_dropout",
    "sensor_drift",
)


def find_scenarios_dir() -> Optional[Path]:
    """Locate `<repo>/config/scenarios` containing scenario YAML definitions."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "config" / "scenarios"
        if candidate.is_dir():
            return candidate
    return None


def _normalize_spec(name: str, raw: dict[str, Any]) -> dict[str, Any]:
    raw_fault = raw.get("fault")
    if isinstance(raw_fault, list):
        faults = [str(f) for f in raw_fault if f]
    elif isinstance(raw_fault, str) and raw_fault:
        faults = [raw_fault]
    else:
        faults = []

    raw_exp_comps = raw.get("expected_components") or raw.get("target_components")
    if isinstance(raw_exp_comps, list) and raw_exp_comps:
        expected_components = [str(c) for c in raw_exp_comps if c]
    elif raw.get("expected_component"):
        expected_components = [str(raw["expected_component"])]
    elif raw.get("target_component"):
        expected_components = [str(raw["target_component"])]
    else:
        expected_components = []

    expected_component = raw.get("expected_component") or (
        expected_components[0] if expected_components else None
    )

    lead_raw = raw.get("expected_lead_time_h")
    if lead_raw is None:
        lead_raw = raw.get("required_lead_time_h")
    expected_lead_time_h = float(lead_raw) if lead_raw is not None else None

    disruption = raw.get("disruption") if isinstance(raw.get("disruption"), dict) else None

    fault_type = raw.get("fault_type")
    if not fault_type:
        if len(faults) > 1:
            fault_type = "multi_fault"
        elif len(faults) == 1:
            fault_type = faults[0]
        elif disruption:
            fault_type = f"sensor_{disruption.get('kind', 'fault')}"
        else:
            fault_type = "none"

    return {
        "name": name,
        "description": str(raw.get("description", "")),
        "challenge": str(raw.get("challenge", "custom")),
        "fault": raw_fault,
        "faults": faults,
        "fault_type": str(fault_type),
        "expected_component": str(expected_component) if expected_component else None,
        "expected_components": expected_components,
        "expected_lead_time_h": expected_lead_time_h,
        "shape": str(raw.get("shape", "power")),
        "hours": float(raw.get("hours", 48.0)),
        "seed": int(raw.get("seed", 42)),
        "load_mean": float(raw.get("load_mean", 0.75)),
        "load_amp": float(raw.get("load_amp", 0.30)),
        "ambient_mean": float(raw.get("ambient_mean", 28.0)),
        "ambient_amp": float(raw.get("ambient_amp", 8.0)),
        "onset_h": float(raw["onset_h"]) if raw.get("onset_h") is not None else None,
        "fail_h": float(raw["fail_h"]) if raw.get("fail_h") is not None else None,
        "disruption": disruption,
        "is_core": name in CORE_SCENARIOS,
    }


@lru_cache(maxsize=4)
def _load_catalog_cached(scenarios_dir_str: str) -> dict[str, dict[str, Any]]:
    sdir = Path(scenarios_dir_str)
    parsed: dict[str, dict[str, Any]] = {}
    for yf in sorted(sdir.glob("*.yaml")):
        if yf.name.startswith("whatif_"):
            continue
        raw = yaml.safe_load(yf.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("name") or yf.stem)
        parsed[name] = _normalize_spec(name, raw)

    ordered: dict[str, dict[str, Any]] = {}
    for core_name in CORE_SCENARIOS:
        if core_name in parsed:
            ordered[core_name] = parsed[core_name]
    for extra_name in sorted(parsed):
        if extra_name not in ordered:
            ordered[extra_name] = parsed[extra_name]
    return ordered


def load_scenario_catalog(scenarios_dir: Optional[Path] = None) -> dict[str, dict[str, Any]]:
    """Return scenario specs keyed by name from `<repo>/config/scenarios/*.yaml`."""
    resolved = scenarios_dir or find_scenarios_dir()
    if resolved is None or not resolved.is_dir():
        raise FileNotFoundError("Could not locate config/scenarios directory")
    return {k: dict(v) for k, v in _load_catalog_cached(str(resolved.resolve())).items()}


def list_scenario_names(include_extended: bool = True) -> list[str]:
    catalog = load_scenario_catalog()
    if include_extended:
        return list(catalog.keys())
    return [name for name in CORE_SCENARIOS if name in catalog]


def scenario_public_metadata(name: str) -> dict[str, Any]:
    """Return UI-facing scenario metadata for a single scenario."""
    catalog = load_scenario_catalog()
    if name not in catalog:
        raise KeyError(name)
    s = catalog[name]
    return {
        "name": s["name"],
        "description": s["description"],
        "challenge": s["challenge"],
        "fault_type": s["fault_type"],
        "faults": list(s["faults"]),
        "expected_component": s["expected_component"],
        "expected_components": list(s["expected_components"]),
        "expected_lead_time_h": s["expected_lead_time_h"],
        "shape": s["shape"],
        "has_disruption": bool(s["disruption"]),
        "is_core": bool(s["is_core"]),
    }


def list_scenario_metadata(include_extended: bool = True) -> list[dict[str, Any]]:
    return [scenario_public_metadata(n) for n in list_scenario_names(include_extended=include_extended)]
