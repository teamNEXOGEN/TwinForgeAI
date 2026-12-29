"""Signal-pattern rules mapping signed deviations to centrifugal pump failure modes."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class FailureSignature:
    """Expected signed signal pattern for a failure mode (domain heuristic)."""

    name: str
    component: str
    expected_directions: dict[str, int]  # +1 = rise, -1 = fall, 0 = steady
    description: str


# Centrifugal water pump failure signatures (PDF pages 2-3): report as likely source only.
PUMP_FAILURE_SIGNATURES: tuple[FailureSignature, ...] = (
    FailureSignature(
        name="bearing_wear",
        component="bearing",
        expected_directions={"vibration": 1, "bearing_temp": 1, "rpm": 0, "suction_pressure": 0},
        description="Vibration and bearing temperature rise while RPM and suction pressure stay steady.",
    ),
    FailureSignature(
        name="cavitation",
        component="impeller",
        expected_directions={
            "suction_pressure": -1,
            "vibration": 1,
            "flow_rate": -1,
            "discharge_pressure": -1,
        },
        description="Suction pressure falls, vibration rises, and flow/discharge pressure drop.",
    ),
    FailureSignature(
        name="overheating",
        component="motor",
        expected_directions={"motor_temp": 1, "motor_current": 1},
        description="Motor temperature and current rise beyond load/ambient expectation.",
    ),
    FailureSignature(
        name="seal_leakage",
        component="mechanical_seal",
        expected_directions={"seal_leakage": 1, "discharge_pressure": -1, "flow_rate": -1},
        description="Seal leakage rises with a drop in discharge pressure and flow rate.",
    ),
    FailureSignature(
        name="suction_blockage",
        component="suction_line",
        expected_directions={"suction_pressure": -1, "flow_rate": -1, "vibration": 0},
        description="Suction pressure and flow rate fall due to suction line/strainer blockage.",
    ),
    FailureSignature(
        name="shaft_misalignment",
        component="shaft",
        expected_directions={"vibration": 1, "rpm": -1, "bearing_temp": 0, "suction_pressure": 0},
        description="Shaft vibration rises with RPM drop while bearing temperature stays near normal.",
    ),
    FailureSignature(
        name="wear_ring_clearance",
        component="wear_rings",
        expected_directions={"flow_rate": -1, "discharge_pressure": -1, "rpm": 0, "seal_leakage": 0},
        description="Flow and discharge pressure fall at steady RPM without seal leakage.",
    ),
    FailureSignature(
        name="coupling_looseness",
        component="coupling",
        expected_directions={
            "vibration": 1,
            "bearing_temp": 0,
            "suction_pressure": 0,
            "flow_rate": 0,
        },
        description="Coupling vibration rises with RPM jitter while bearing temperature and suction stay normal.",
    ),
    FailureSignature(
        name="volute_erosion",
        component="volute_casing",
        expected_directions={"discharge_pressure": -1, "flow_rate": -1, "vibration": 0, "seal_leakage": 0},
        description="Volute casing erosion reduces discharge head and flow rate without seal leakage or high vibration.",
    ),
)

_SIGNAL_ALIASES: dict[str, tuple[str, ...]] = {
    "vibration": ("vibration", "a_vib"),
    "bearing_temp": ("bearing_temp", "a_temp"),
    "motor_temp": ("motor_temp", "b_temp"),
    "motor_current": ("motor_current",),
    "suction_pressure": ("suction_pressure",),
    "discharge_pressure": ("discharge_pressure", "b_pressure"),
    "flow_rate": ("flow_rate",),
    "rpm": ("rpm",),
    "seal_leakage": ("seal_leakage",),
}


def _lookup_signal_z(z_values: Mapping[str, float], canonical: str) -> float | None:
    if canonical in z_values and z_values[canonical] is not None:
        return float(z_values[canonical])
    for alias in _SIGNAL_ALIASES.get(canonical, ()):
        if alias in z_values and z_values[alias] is not None:
            return float(z_values[alias])
    return None


def match_failure_modes(
    signed_z: Mapping[str, float],
    z_threshold: float = 2.0,
    steady_threshold: float = 1.5,
    signatures: tuple[FailureSignature, ...] = PUMP_FAILURE_SIGNATURES,
) -> list[dict[str, Any]]:
    """Score signed signal z-values against pump failure mode signatures."""
    candidates: list[dict[str, Any]] = []
    soft_threshold = max(1.0, 0.55 * float(z_threshold))

    for sig in signatures:
        active_specs = {k: v for k, v in sig.expected_directions.items() if v != 0}
        steady_specs = {k: v for k, v in sig.expected_directions.items() if v == 0}

        matched_signals: list[str] = []
        soft_matched = 0.0
        contradicting_signals: list[str] = []
        observed_active = 0
        score_sum = 0.0

        for sig_name, direction in active_specs.items():
            val = _lookup_signal_z(signed_z, sig_name)
            if val is None or val != val:
                continue
            observed_active += 1
            signed_match = val * direction
            if signed_match >= z_threshold:
                matched_signals.append(sig_name)
                soft_matched += 1.0
                score_sum += min(signed_match / z_threshold, 3.0)
            elif signed_match >= soft_threshold:
                soft_matched += 0.45
                score_sum += 0.45 * (signed_match / z_threshold)
            elif signed_match <= -z_threshold:
                contradicting_signals.append(sig_name)
                score_sum -= 1.0

        if not matched_signals or observed_active == 0:
            continue

        steady_bonus = 0.0
        for sig_name in steady_specs:
            val = _lookup_signal_z(signed_z, sig_name)
            if val is not None and val == val:
                if abs(val) <= steady_threshold:
                    steady_bonus += 0.25
                else:
                    steady_bonus -= 0.45 * min(abs(val) / max(steady_threshold, 0.1), 2.5)

        coverage_ratio = min(1.0, soft_matched / max(len(active_specs), 1))
        max_possible = float(len(active_specs)) * 3.0 + 0.25 * len(steady_specs)
        raw_confidence = ((score_sum + steady_bonus) / max(max_possible, 1.0)) * coverage_ratio
        confidence = float(max(0.0, min(1.0, raw_confidence)))

        candidates.append(
            {
                "failure_mode": sig.name,
                "likely_component": sig.component,
                "confidence": round(confidence, 4),
                "matched_signals": matched_signals,
                "contradicting_signals": contradicting_signals,
                "description": sig.description,
            }
        )

    candidates.sort(
        key=lambda item: (
            round(item["confidence"], 4),
            len(item["matched_signals"]),
        ),
        reverse=True,
    )
    return candidates
