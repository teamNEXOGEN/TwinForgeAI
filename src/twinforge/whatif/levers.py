"""Validation and application of A3 what-if levers on a copy of twin state."""

from __future__ import annotations

from copy import deepcopy
from collections.abc import Mapping
from typing import Any


LEVER_BOUNDS: dict[str, tuple[float, float]] = {
    "load_factor": (0.3, 1.5),
    "ambient_delta": (-15.0, 20.0),
    "extra_damage": (0.0, 0.8),
    "repair_at_h": (0.0, 48.0),
}


def validate_levers(
    load_factor: float = 1.0,
    ambient_delta: float = 0.0,
    extra_damage: float = 0.0,
    repair_at_h: int | float | None = None,
    hours: int = 48,
) -> dict[str, Any]:
    """Validate A3 what-if lever inputs against blueprint bounds."""
    lf = float(load_factor)
    ad = float(ambient_delta)
    ed = float(extra_damage)
    if not (LEVER_BOUNDS["load_factor"][0] <= lf <= LEVER_BOUNDS["load_factor"][1]):
        raise ValueError(f"load_factor {lf} out of range {LEVER_BOUNDS['load_factor']}")
    if not (LEVER_BOUNDS["ambient_delta"][0] <= ad <= LEVER_BOUNDS["ambient_delta"][1]):
        raise ValueError(f"ambient_delta {ad} out of range {LEVER_BOUNDS['ambient_delta']}")
    if not (LEVER_BOUNDS["extra_damage"][0] <= ed <= LEVER_BOUNDS["extra_damage"][1]):
        raise ValueError(f"extra_damage {ed} out of range {LEVER_BOUNDS['extra_damage']}")

    rep: int | None = None
    if repair_at_h is not None:
        rep_f = float(repair_at_h)
        if not (LEVER_BOUNDS["repair_at_h"][0] <= rep_f <= LEVER_BOUNDS["repair_at_h"][1]):
            raise ValueError(f"repair_at_h {rep_f} out of range {LEVER_BOUNDS['repair_at_h']}")
        rep = int(round(rep_f))

    if hours < 1 or hours > 168:
        raise ValueError("hours must be between 1 and 168")

    return {
        "load_factor": lf,
        "ambient_delta": ad,
        "extra_damage": ed,
        "repair_at_h": rep,
        "hours": int(hours),
    }


def apply_levers_to_snapshot(
    snapshot: Mapping[str, Any],
    component: str,
    load_factor: float = 1.0,
    ambient_delta: float = 0.0,
    extra_damage: float = 0.0,
) -> dict[str, Any]:
    """Return a modified deep copy of `snapshot` without altering the live twin."""
    if component not in snapshot.get("components", {}):
        raise KeyError(f"Unknown component '{component}' in snapshot")

    copy_snap = deepcopy(dict(snapshot))
    base_load = copy_snap.get("load")
    base_amb = copy_snap.get("ambient")
    copy_snap["load"] = (0.7 if base_load is None else float(base_load)) * float(load_factor)
    copy_snap["ambient"] = (30.0 if base_amb is None else float(base_amb)) + float(ambient_delta)

    comp = copy_snap["components"][component]
    comp["index"] = min(1.0, max(0.0, float(comp.get("index", 0.0)) + float(extra_damage)))
    comp["health"] = round(100.0 * max(0.0, 1.0 - comp["index"]), 1)
    return copy_snap
