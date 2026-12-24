"""Stated what-if degradation acceleration law (chosen engineering assumption, not learned)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def acceleration_factor(
    load_factor: float = 1.0,
    ambient_delta: float = 0.0,
    load_exponent: float = 3.0,
    ambient_rate_per_degC: float = 0.02,
) -> float:
    """Compute multiplicative degradation acceleration factor.

    Law: (load_factor ** load_exponent) * max(0.0, 1.0 + ambient_rate_per_degC * ambient_delta).
    Always non-decreasing with load_factor when load_exponent >= 0.
    """
    if load_factor < 0.0:
        raise ValueError("load_factor must be non-negative")
    load_term = float(load_factor) ** float(load_exponent)
    ambient_term = max(0.0, 1.0 + float(ambient_rate_per_degC) * float(ambient_delta))
    return float(load_term * ambient_term)


def stated_assumptions(
    whatif_cfg: Mapping[str, Any],
    include_monte_carlo: bool = False,
    n_draws: int = 1000,
    maintenance_cfg: Mapping[str, Any] | None = None,
) -> list[str]:
    """Return human-readable disclosures of the what-if physical and statistical assumptions."""
    exp = whatif_cfg["load_exponent"]
    amb_rate = float(whatif_cfg["ambient_rate_per_degC"])
    assumptions = [
        f"degradation rate scales with load^{exp}",
        f"+{amb_rate:.0%} rate per +1 degC",
        "no new fault mode appears",
    ]
    if include_monte_carlo:
        assumptions.extend(
            [
                f"failure probabilities estimated via {int(n_draws)} Monte Carlo trajectories from calibrated RUL distribution",
                "sensitivity band sweeps load_exponent in {2, 3, 4} and ambient_rate_per_degC in {0.01, 0.02, 0.03}",
            ]
        )
        if maintenance_cfg is not None:
            rc = float(maintenance_cfg.get("repair_cost", 5.0))
            fc = float(maintenance_cfg.get("failure_cost", 50.0))
            lt = float(maintenance_cfg.get("lead_time_h", 12.0))
            assumptions.append(
                f"decision costs use repair_cost={rc}, failure_cost={fc}, lead_time_h={lt}"
            )
    return assumptions
