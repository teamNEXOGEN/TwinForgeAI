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


def stated_assumptions(whatif_cfg: Mapping[str, Any]) -> list[str]:
    """Return human-readable disclosures of the acceleration assumptions."""
    exp = whatif_cfg["load_exponent"]
    amb_rate = float(whatif_cfg["ambient_rate_per_degC"])
    return [
        f"degradation rate scales with load^{exp}",
        f"+{amb_rate:.0%} rate per +1 degC",
        "no new fault mode appears",
    ]
