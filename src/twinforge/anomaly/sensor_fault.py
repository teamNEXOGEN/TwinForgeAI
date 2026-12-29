"""Distinguish broken, stuck, spiking, or drifting sensors from genuine asset faults."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd


# Signals that physically corroborate one another on the centrifugal water pump.
DEFAULT_COUPLED_GROUPS: tuple[tuple[str, ...], ...] = (
    ("vibration", "bearing_temp"),
    ("vibration", "rpm"),
    ("suction_pressure", "discharge_pressure", "flow_rate", "vibration"),
    ("motor_temp", "motor_current"),
    ("seal_leakage", "discharge_pressure", "flow_rate"),
    ("a_temp", "a_vib"),
    ("b_pressure", "b_temp"),
)


# Expected physical sign alignment (+1 = same direction, -1 = opposite direction)
# for coupled sensor pairs when a real asset fault develops.
DEFAULT_COUPLED_PAIR_SIGNS: dict[frozenset[str], int] = {
    frozenset(("vibration", "bearing_temp")): 1,
    frozenset(("motor_temp", "motor_current")): 1,
    frozenset(("suction_pressure", "flow_rate")): 1,
    frozenset(("discharge_pressure", "flow_rate")): 1,
    frozenset(("suction_pressure", "discharge_pressure")): 1,
    frozenset(("suction_pressure", "vibration")): -1,
    frozenset(("discharge_pressure", "vibration")): -1,
    frozenset(("flow_rate", "vibration")): -1,
    frozenset(("seal_leakage", "discharge_pressure")): -1,
    frozenset(("seal_leakage", "flow_rate")): -1,
    frozenset(("a_temp", "a_vib")): 1,
    frozenset(("b_pressure", "b_temp")): -1,
}


def _aligned_peer_strength(sig: str, z_val: float, peer: str, p_val: float) -> float:
    """Return physical corroboration magnitude (>= 0) respecting expected directional coupling."""
    if p_val is None or np.isnan(p_val):
        return 0.0
    pair = frozenset((sig, peer))
    expected_sign = DEFAULT_COUPLED_PAIR_SIGNS.get(pair)
    if expected_sign is not None:
        if z_val == 0.0:
            return 0.0
        same_sign = (z_val * p_val) > 0
        if (expected_sign == 1 and not same_sign) or (expected_sign == -1 and same_sign):
            return 0.0
        return abs(float(p_val))
    if pair == frozenset(("vibration", "rpm")):
        # Misalignment raises vibration (+) and lowers rpm (-)
        if sig == "vibration" and z_val >= 1.25 and p_val <= -1.0:
            return abs(float(p_val))
        if sig == "rpm" and z_val <= -1.0 and p_val >= 1.25:
            return abs(float(p_val))
        return 0.0
    return abs(float(p_val))


def classify_sensor_vs_asset(
    signed_z: Mapping[str, float],
    quality_flags: Mapping[str, str] | None = None,
    spike_flags: Mapping[str, bool] | None = None,
    z_threshold: float = 3.0,
    coupled_groups: tuple[tuple[str, ...], ...] = DEFAULT_COUPLED_GROUPS,
    z_std: Mapping[str, float] | None = None,
    drift_signals: Sequence[str] | None = None,
    pre_faulty_sensors: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Separate likely sensor malfunction from physically consistent asset degradation.

    Uses cross-signal signed consistency and peer volatility to isolate single-channel
    drifting/faulty sensors while preserving corroborated faults and real single-signal-led
    coupling looseness (vibration + RPM variance) or early hydraulic/thermal faults.
    """
    quality_flags = dict(quality_flags or {})
    spike_flags = dict(spike_flags or {})

    bad_quality = {
        sig: flag
        for sig, flag in quality_flags.items()
        if flag not in ("ok", None, "")
    }
    spiking = [sig for sig, is_spike in spike_flags.items() if bool(is_spike)]
    pre_faulty = {s for s in (pre_faulty_sensors or ()) if s in signed_z}
    suspect_bad = set(bad_quality) | set(spiking) | pre_faulty
    drift_set = set(drift_signals or ())

    deviating = {
        sig: float(val)
        for sig, val in signed_z.items()
        if sig not in suspect_bad
        and val is not None
        and not np.isnan(val)
        and (
            abs(float(val)) >= z_threshold
            or (sig in drift_set and abs(float(val)) >= 1.1)
        )
    }

    corroborated: set[str] = set()
    isolated: set[str] = set()

    for sig, z_val in deviating.items():
        peers: set[str] = set()
        for group in coupled_groups:
            if sig in group:
                peers.update(
                    s for s in group if s != sig and s in signed_z and s not in suspect_bad
                )

        if not peers:
            if sig in drift_set and abs(z_val) < z_threshold:
                isolated.add(sig)
            else:
                corroborated.add(sig)
            continue

        peer_aligned = [
            _aligned_peer_strength(sig, z_val, p, float(signed_z[p]))
            for p in peers
            if signed_z[p] is not None and not np.isnan(signed_z[p])
        ]
        # Volatility corroboration requires genuine non-noise elevation on peer
        # (e.g., coupling_looseness couples strong +vibration with elevated rpm jitter).
        peer_vol_moved = bool(
            z_std is not None
            and any(
                z_std.get(p) is not None
                and not np.isnan(float(z_std[p]))
                and (
                    (
                        float(z_std[p]) >= 1.75
                        and abs(z_val) >= 2.0
                        and (
                            frozenset((sig, p)) not in DEFAULT_COUPLED_PAIR_SIGNS
                            or _aligned_peer_strength(sig, z_val, p, float(signed_z[p])) >= 0.9
                        )
                    )
                    or (
                        sig == "vibration"
                        and z_val >= 1.65
                        and p == "rpm"
                        and float(z_std[p]) >= 1.25
                    )
                )
                for p in peers
                if signed_z.get(p) is not None and not np.isnan(float(signed_z[p]))
            )
        )
        strong_aligned = [v for v in peer_aligned if v >= 0.85]
        peer_moved = (
            any(v >= 1.55 for v in peer_aligned)
            or (abs(z_val) < 2.2 and any(v >= 1.15 for v in peer_aligned))
            or (len(strong_aligned) >= 2 and sum(strong_aligned) >= 2.0)
            or peer_vol_moved
            or (
                sig == "vibration"
                and z_val >= 1.25
                and "rpm" in peers
                and signed_z.get("rpm") is not None
                and not np.isnan(float(signed_z["rpm"]))
                and float(signed_z["rpm"]) <= -1.0
            )
        )
        if peer_moved:
            corroborated.add(sig)
        elif abs(z_val) >= z_threshold or sig in drift_set:
            isolated.add(sig)

    faulty_sensors = sorted(suspect_bad | isolated)

    if corroborated:
        return {
            "classification": "asset_fault",
            "is_sensor_fault": False,
            "is_asset_fault": True,
            "faulty_sensors": faulty_sensors,
            "quality_issues": bad_quality,
            "spike_signals": spiking,
            "corroborated_signals": sorted(corroborated),
            "reason": f"consistent cross-signal deviation on {', '.join(sorted(corroborated))}",
        }

    if faulty_sensors:
        reason = (
            f"quality/spike check flagged sensors: {', '.join(sorted(suspect_bad))}"
            if suspect_bad and not isolated
            else (
                f"isolated drift/bias on {', '.join(faulty_sensors)} without corroboration "
                "from physically coupled signals"
            )
        )
        return {
            "classification": "sensor_fault",
            "is_sensor_fault": True,
            "is_asset_fault": False,
            "faulty_sensors": faulty_sensors,
            "quality_issues": bad_quality,
            "spike_signals": spiking,
            "corroborated_signals": [],
            "reason": reason,
        }

    return {
        "classification": "normal",
        "is_sensor_fault": False,
        "is_asset_fault": False,
        "faulty_sensors": [],
        "quality_issues": {},
        "spike_signals": [],
        "corroborated_signals": [],
        "reason": "all signals within expected bounds",
    }


def detect_sensor_drift(
    residuals: pd.Series | Sequence[float],
    min_samples: int = 30,
    slope_z_threshold: float = 2.0,
) -> dict[str, Any]:
    """Detect monotonic sensor drift in a single residual series using causal trailing samples."""
    arr = np.asarray(residuals, dtype=float)
    arr = arr[~np.isnan(arr)]
    if len(arr) < min_samples:
        return {"drifting": False, "mean_shift": 0.0, "monotonic_ratio": 0.0}

    recent = arr[-min_samples:]
    half = min_samples // 2
    first_mean = float(np.mean(recent[:half]))
    second_mean = float(np.mean(recent[half:]))
    spread = max(float(np.std(recent[:half])), 1e-6)
    shift = abs(second_mean - first_mean) / spread

    diffs = np.diff(recent)
    pos_ratio = float(np.mean(diffs > 0))
    neg_ratio = float(np.mean(diffs < 0))
    monotonic_ratio = max(pos_ratio, neg_ratio)

    drifting = shift >= slope_z_threshold and monotonic_ratio >= 0.55
    return {
        "drifting": bool(drifting),
        "mean_shift": round(float(shift), 4),
        "monotonic_ratio": round(monotonic_ratio, 4),
    }
