"""What-if simulation: project a copy of the current twin state under changed conditions."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pandas as pd

from .acceleration import acceleration_factor, stated_assumptions
from .levers import apply_levers_to_snapshot, validate_levers


def run(
    snapshot: Mapping[str, Any],
    component: str,
    rate_per_h: float,
    baseline: Any,
    profile: Mapping[str, Any],
    load_factor: float = 1.0,
    ambient_delta: float = 0.0,
    extra_damage: float = 0.0,
    repair_at_h: int | None = None,
    hours: int = 48,
) -> dict[str, Any]:
    """Simulate a copy of the twin state hour by hour for `hours` ahead."""
    levers = validate_levers(
        load_factor=load_factor,
        ambient_delta=ambient_delta,
        extra_damage=extra_damage,
        repair_at_h=repair_at_h,
        hours=hours,
    )
    cfg = profile["whatif"]
    modified_snap = apply_levers_to_snapshot(
        snapshot,
        component=component,
        load_factor=levers["load_factor"],
        ambient_delta=levers["ambient_delta"],
        extra_damage=levers["extra_damage"],
    )

    load = float(modified_snap["load"])
    ambient = float(modified_snap["ambient"])
    index0 = float(modified_snap["components"][component]["index"])

    accel = acceleration_factor(
        load_factor=levers["load_factor"],
        ambient_delta=levers["ambient_delta"],
        load_exponent=float(cfg["load_exponent"]),
        ambient_rate_per_degC=float(cfg["ambient_rate_per_degC"]),
    )
    rate = max(float(rate_per_h), 0.0) * accel

    path: list[float] = []
    idx = index0
    rep_h = levers["repair_at_h"]
    for h in range(levers["hours"] + 1):
        if rep_h is not None and h >= rep_h:
            # Repair resets degraded index toward baseline without ever raising a healthy index.
            idx = min(idx, 0.05)
            rate = 0.0
        path.append(round(min(idx, 1.5), 4))
        idx += rate

    crossing = next((h for h, v in enumerate(path) if v >= 1.0), None)
    hours_above_limit = sum(1 for v in path if v >= 1.0)
    expected = baseline.expected(pd.DataFrame({"load": [load], "ambient": [ambient]})).iloc[0]
    lo, hi = baseline.load_range

    return {
        "component": component,
        "load": round(load, 3),
        "ambient": round(ambient, 2),
        "index_path": path,
        "hours_to_limit": crossing,
        "peak_index": max(path),
        "hours_above_limit": hours_above_limit,
        "expected_healthy_signals": {k: round(float(v), 2) for k, v in expected.items()},
        "extrapolating": not (lo <= load <= hi),
        "assumptions": stated_assumptions(cfg),
    }
