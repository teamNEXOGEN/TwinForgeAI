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


def classify_sensor_vs_asset(
    signed_z: Mapping[str, float],
    quality_flags: Mapping[str, str] | None = None,
    spike_flags: Mapping[str, bool] | None = None,
    z_threshold: float = 3.0,
    coupled_groups: tuple[tuple[str, ...], ...] = DEFAULT_COUPLED_GROUPS,
    z_std: Mapping[str, float] | None = None,
    drift_signals: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Separate likely sensor malfunction from physically consistent asset degradation.

    Preserves corroborated asset faults detected by healthy-quality sensors even when
    an unrelated channel is stuck, missing, spiking, or drifting.
    """
    quality_flags = dict(quality_flags or {})
    spike_flags = dict(spike_flags or {})

    bad_quality = {
        sig: flag
        for sig, flag in quality_flags.items()
        if flag not in ("ok", None, "")
    }
    spiking = [sig for sig, is_spike in spike_flags.items() if bool(is_spike)]
    suspect_bad = set(bad_quality) | set(spiking)
    drift_set = set(drift_signals or ())

    deviating = {
        sig: float(val)
        for sig, val in signed_z.items()
        if sig not in suspect_bad
        and val is not None
        and not np.isnan(val)
        and (
            abs(float(val)) >= z_threshold
            or (sig in drift_set and abs(float(val)) >= 1.5)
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

        peer_z_abs = [
            abs(float(signed_z[p]))
            for p in peers
            if signed_z[p] is not None and not np.isnan(signed_z[p])
        ]
        peer_vol_moved = bool(
            z_std is not None
            and any(
                z_std.get(p) is not None
                and not np.isnan(float(z_std[p]))
                and (
                    float(z_std[p]) >= 1.65
                    or (
                        float(z_std.get(sig, 0.0) or 0.0) >= 1.6
                        and float(z_std[p]) >= 1.40
                    )
                    or (sig == "vibration" and p == "rpm" and float(z_std[p]) >= 1.25)
                )
                for p in peers
            )
        )
        peer_moved = (
            any(v >= 1.8 for v in peer_z_abs)
            or (abs(z_val) < 2.2 and any(v >= 1.0 for v in peer_z_abs))
            or (len(peer_z_abs) >= 2 and sum(peer_z_abs) >= 2.2)
            or peer_vol_moved
            or (
                sig == "vibration"
                and "rpm" in peers
                and abs(float(signed_z.get("rpm") or 0.0)) >= 1.1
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
