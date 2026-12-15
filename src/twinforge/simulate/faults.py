"""Degradation curves, pump failure-mode signal effects, and sensor-disruption injectors."""

from __future__ import annotations

import numpy as np
import pandas as pd


PUMP_FAULT_MODES: tuple[str, ...] = (
    "bearing_wear",
    "cavitation",
    "overheating",
    "seal_leakage",
    "suction_blockage",
    "shaft_misalignment",
    "coupling_looseness",
    "volute_erosion",
    "wear_ring_clearance",
)


def degradation_curve(
    t_hours: np.ndarray,
    onset_h: float,
    fail_h: float,
    shape: str = "power",
    exponent: float = 1.4,
    load: np.ndarray | None = None,
    ambient: np.ndarray | None = None,
    repair_h: float | None = None,
    step_jump: float = 0.25,
) -> np.ndarray:
    """Generate a damage trajectory in [0.0, 1.2] with configurable degradation physics.

    Supported shapes (Blueprint Section 4.2):
    - 'linear': damage grows linearly from onset_h to 1.0 at fail_h
    - 'power' / 'accelerating': damage proportional to ((t - onset)/(fail - onset))^exponent
    - 'step' / 'sudden': sudden offset at onset_h followed by gradual drift
    - 'load_driven': cumulative wear rate proportional to load^3 and ambient temperature
    - optional `repair_h`: resets damage to 0.05 at/after repair_h
    """
    t = np.asarray(t_hours, dtype=float)
    if fail_h <= onset_h:
        raise ValueError("fail_h must be greater than onset_h")

    progress = np.clip((t - float(onset_h)) / (float(fail_h) - float(onset_h)), 0.0, 1.2)

    if shape == "linear":
        damage = progress
    elif shape in ("power", "accelerating"):
        damage = progress ** float(exponent)
    elif shape in ("step", "sudden"):
        active = t >= float(onset_h)
        drift = (1.0 - step_jump) * progress
        damage = np.where(active, np.clip(step_jump + drift, 0.0, 1.2), 0.0)
    elif shape == "load_driven":
        n = len(t)
        dt = np.diff(t, prepend=t[0])
        load_arr = np.asarray(load, dtype=float) if load is not None else np.full(n, 0.7)
        amb_arr = np.asarray(ambient, dtype=float) if ambient is not None else np.full(n, 28.0)
        base_rate = 1.0 / (float(fail_h) - float(onset_h))
        accel = (load_arr / 0.7) ** 3.0 * np.maximum(0.1, 1.0 + 0.02 * (amb_arr - 28.0))
        inc = np.where(t >= float(onset_h), base_rate * accel * dt, 0.0)
        damage = np.clip(np.cumsum(inc), 0.0, 1.2)
    else:
        raise ValueError(f"Unknown degradation shape '{shape}'")

    if repair_h is not None:
        damage = np.where(t >= float(repair_h), 0.05, damage)

    return damage


def apply_pump_fault_effects(
    signals: dict[str, np.ndarray],
    fault_mode: str,
    damage: np.ndarray,
    rng: np.random.Generator,
) -> dict[str, np.ndarray]:
    """Apply physical failure-mode signatures to centrifugal pump telemetry signals.

    Effect sizes are varied by +/-15% per run so the predictor cannot memorize exact
    constants (Blueprint Section 10.4 / 10.22).
    """
    out = {k: np.array(v, dtype=float, copy=True) for k, v in signals.items()}
    d = np.asarray(damage, dtype=float)
    scale = rng.uniform(0.85, 1.15, 4)

    if fault_mode == "bearing_wear":
        out["vibration"] += 3.2 * scale[0] * d
        out["bearing_temp"] += 16.0 * scale[1] * d
    elif fault_mode == "cavitation":
        out["suction_pressure"] -= 1.1 * scale[0] * d
        instability = rng.normal(0.0, 0.45, len(d)) * d
        out["vibration"] += 3.6 * scale[1] * d + np.abs(instability)
        out["flow_rate"] -= 22.0 * scale[2] * d + 4.0 * instability
        out["discharge_pressure"] -= 1.8 * scale[3] * d + 0.35 * instability
    elif fault_mode == "overheating":
        out["motor_temp"] += 22.0 * scale[0] * d
        out["motor_current"] += 6.5 * scale[1] * d
    elif fault_mode == "seal_leakage":
        out["seal_leakage"] += 18.0 * scale[0] * d
        out["discharge_pressure"] -= 1.3 * scale[1] * d
        out["flow_rate"] -= 14.0 * scale[2] * d
    elif fault_mode == "suction_blockage":
        # Strainer/suction blockage drops suction pressure and flow, triggering cavitation at higher damage.
        out["suction_pressure"] -= 1.35 * scale[0] * d
        out["flow_rate"] -= 25.0 * scale[1] * d
        cav_trigger = np.maximum(0.0, d - 0.35)
        out["vibration"] += 2.4 * scale[2] * cav_trigger
    elif fault_mode == "shaft_misalignment":
        out["vibration"] += 3.8 * scale[0] * d
        out["rpm"] -= 45.0 * scale[1] * d + rng.normal(0.0, 8.0, len(d)) * d
    elif fault_mode == "coupling_looseness":
        out["vibration"] += 3.4 * scale[0] * d + np.abs(rng.normal(0.0, 0.5, len(d))) * d
        out["rpm"] += rng.normal(0.0, 22.0, len(d)) * d
    elif fault_mode == "volute_erosion":
        out["discharge_pressure"] -= 2.1 * scale[0] * d
        out["flow_rate"] -= 18.0 * scale[1] * d
    elif fault_mode == "wear_ring_clearance":
        out["flow_rate"] -= 24.0 * scale[0] * d
        out["discharge_pressure"] -= 1.9 * scale[1] * d
    else:
        raise ValueError(f"Unknown pump fault mode '{fault_mode}'")

    return out


def inject_sensor_disruption(
    df: pd.DataFrame,
    kind: str,
    signal: str,
    start_idx: int,
    end_idx: int | None = None,
    stuck_value: float | None = None,
    out_of_range_value: float = 999.0,
    drift_total: float = 15.0,
) -> tuple[pd.DataFrame, np.ndarray]:
    """Inject a controlled sensor disruption and return (disrupted_df, injected_mask)."""
    if signal not in df.columns:
        raise ValueError(f"Signal '{signal}' not found in DataFrame")

    out = df.copy()
    n = len(out)
    stop = n if end_idx is None else min(n, int(end_idx))
    start = max(0, int(start_idx))
    mask = np.zeros(n, dtype=bool)
    mask[start:stop] = True

    if kind == "dropout":
        out.loc[mask, signal] = np.nan
    elif kind == "stuck":
        val = float(out.loc[start, signal]) if stuck_value is None else float(stuck_value)
        out.loc[mask, signal] = val
    elif kind == "out_of_range":
        out.loc[mask, signal] = float(out_of_range_value)
    elif kind == "spike":
        if start < stop:
            spike_mask = np.zeros(n, dtype=bool)
            spike_mask[start] = True
            out.loc[spike_mask, signal] = float(out_of_range_value)
            mask = spike_mask
    elif kind == "drift":
        count = max(1, stop - start)
        out.loc[mask, signal] = out.loc[mask, signal].astype(float) + np.linspace(0.0, float(drift_total), count)
    else:
        raise ValueError(f"Unknown sensor disruption kind '{kind}'")

    return out, mask
