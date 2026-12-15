"""Compare baseline against multiple what-if futures side by side."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .scenario import run


def compare_scenarios(
    snapshot: Mapping[str, Any],
    component: str,
    rate_per_h: float,
    baseline: Any,
    profile: Mapping[str, Any],
    scenarios: Mapping[str, Mapping[str, Any]],
    hours: int = 48,
) -> dict[str, Any]:
    """Run an unchanged baseline plus named scenario modifications and compare outcomes."""
    base_res = run(
        snapshot,
        component=component,
        rate_per_h=rate_per_h,
        baseline=baseline,
        profile=profile,
        hours=hours,
    )

    comparisons: dict[str, dict[str, Any]] = {}
    for name, changes in scenarios.items():
        mod = run(
            snapshot,
            component=component,
            rate_per_h=rate_per_h,
            baseline=baseline,
            profile=profile,
            hours=hours,
            **dict(changes),
        )
        base_cross = base_res["hours_to_limit"]
        mod_cross = mod["hours_to_limit"]
        delta_hours = (
            mod_cross - base_cross
            if (base_cross is not None and mod_cross is not None)
            else None
        )
        comparisons[name] = {
            **mod,
            "delta_hours_to_limit": delta_hours,
            "delta_peak_index": round(mod["peak_index"] - base_res["peak_index"], 4),
            "delta_hours_above_limit": mod["hours_above_limit"] - base_res["hours_above_limit"],
        }

    return {
        "component": component,
        "baseline": base_res,
        "scenarios": comparisons,
    }
