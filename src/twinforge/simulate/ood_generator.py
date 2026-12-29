"""Second independent telemetry generator with shifted pump physics and OOD stress regimes."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .faults import apply_pump_fault_effects, degradation_curve
from .pump_model import PumpParameters, simulate_healthy_pump_signals


OOD_REGIMES: tuple[str, ...] = (
    "noise_x15",
    "noise_x20",
    "sensor_bias",
    "load_ood_high",
    "severity_ramp",
    "mixed_faults",
)


@dataclass(frozen=True)
class ShiftedPumpParameters(PumpParameters):
    """Pump physics with altered head/flow curves, speed droop, thermal gain, and friction exponent."""

    rated_rpm: float = 1525.0
    rated_flow_m3h: float = 106.0
    rated_head_bar: float = 6.9
    nominal_suction_bar: float = 1.92
    nominal_current_a: float = 19.2
    no_load_current_a: float = 4.9
    base_vibration_mms: float = 1.18
    base_seal_leak_mlmin: float = 0.44


def _shifted_noise(rng: np.random.Generator, scale: float, n: int, heavy_tail: bool = False) -> np.ndarray:
    if heavy_tail:
        # Student-t df=5 scaled to approx unit variance * scale, introducing heavy tails unseen in training
        return rng.standard_t(df=5.0, size=n) * (scale * 0.775)
    return rng.normal(0.0, scale, n)


def generate_pump_ood(
    regime: str,
    *,
    hours: float = 72.0,
    seed: int = 301,
    fault: str | Sequence[str] | None = "bearing_wear",
    onset_h: float = 24.0,
    fail_h: float = 64.0,
    start: str = "2027-02-01",
    params: ShiftedPumpParameters = ShiftedPumpParameters(),
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate out-of-distribution centrifugal pump telemetry under shifted physics.

    Shifted regimes tested without retraining:
    - `noise_x15`: shifted pump geometry + 1.5x measurement noise across channels
    - `noise_x20`: shifted pump geometry + 2.0x heavy-tailed Student-t noise
    - `sensor_bias`: shifted physics + uncalibrated static channel biases (+1.8 C bearing, +0.22 mm/s vib, -0.14 bar)
    - `load_ood_high`: load excursion outside training [0.2, 1.45] pu up to 1.80 pu + nonlinear thermal gain
    - `severity_ramp`: alternating ramp/step damage acceleration with varying fault severity scaling
    - `mixed_faults`: multi-component concurrent faults with shifted nonlinear coupling
    """
    if regime not in OOD_REGIMES:
        raise ValueError(f"Unknown OOD regime '{regime}'; expected one of {OOD_REGIMES}")

    rng = np.random.default_rng(seed)
    n = int(round(hours * 60))
    t = np.arange(n, dtype=float) / 60.0

    if regime == "load_ood_high":
        # Push load above 1.45 training max during peak cycles (up to ~1.80 pu)
        load = np.clip(
            1.18 + 0.58 * np.sin(2.0 * np.pi * t / 20.0) + rng.normal(0.0, 0.04, n),
            0.35,
            1.82,
        )
        ambient_temp = 31.0 + 11.0 * np.sin(2.0 * np.pi * (t - 2.0) / 24.0) + rng.normal(0.0, 0.4, n)
    else:
        load = np.clip(
            0.80 + 0.34 * np.sin(2.0 * np.pi * t / 22.0) + rng.normal(0.0, 0.035, n),
            0.22,
            1.42,
        )
        ambient_temp = 29.5 + 9.0 * np.sin(2.0 * np.pi * (t - 3.0) / 24.0) + rng.normal(0.0, 0.35, n)

    # Shifted hydraulic speed droop & nonlinear affinity deviation vs training baseline
    rpm = (
        params.rated_rpm * (0.90 + 0.10 * np.clip(load, 0.2, 1.85) - 0.015 * np.maximum(0.0, load - 1.3))
        + rng.normal(0.0, 5.0, n)
    )
    signals = simulate_healthy_pump_signals(load, ambient_temp, rng=rng, params=params, rpm_override=rpm)

    # Shifted thermal & friction nonlinearities absent from the training generator
    signals["motor_temp"] += 0.14 * np.maximum(0.0, ambient_temp - 28.0) + 1.8 * np.maximum(0.0, load - 1.35) ** 2
    signals["discharge_pressure"] -= 0.16 * (load ** 2.3 - load ** 2.0)

    noise_mult = 1.5 if regime == "noise_x15" else (2.0 if regime == "noise_x20" else 1.0)
    heavy_tail = regime == "noise_x20"
    if noise_mult > 1.0:
        extra_scale = math_sqrt_var(noise_mult)
        base_noise_stds = {
            "vibration": 0.08,
            "bearing_temp": 0.45,
            "motor_temp": 0.55,
            "suction_pressure": 0.03,
            "discharge_pressure": 0.06,
            "flow_rate": 0.80,
            "rpm": 4.0,
            "motor_current": 0.25,
            "seal_leakage": 0.05,
        }
        for sig_name, sig_std in base_noise_stds.items():
            signals[sig_name] = signals[sig_name] + _shifted_noise(
                rng, sig_std * extra_scale, n, heavy_tail=heavy_tail
            )

    if regime == "sensor_bias":
        signals["bearing_temp"] = signals["bearing_temp"] + 1.85
        signals["vibration"] = signals["vibration"] + 0.22
        signals["suction_pressure"] = np.maximum(0.05, signals["suction_pressure"] - 0.14)
        signals["motor_current"] = signals["motor_current"] + 0.65

    damage = np.zeros(n, dtype=float)
    fault_label = "none"
    if fault:
        modes = [fault] if isinstance(fault, str) else list(fault)
        if regime == "mixed_faults" and len(modes) == 1:
            if modes[0] == "bearing_wear":
                modes = ["bearing_wear", "overheating"]
            elif modes[0] == "cavitation":
                modes = ["cavitation", "seal_leakage"]
            else:
                modes = [modes[0], "wear_ring_clearance"]

        if regime == "severity_ramp":
            base_d = degradation_curve(
                t, onset_h=onset_h, fail_h=fail_h, shape="accelerating", exponent=1.7, load=load, ambient=ambient_temp
            )
            ramp = np.where(t >= onset_h, 0.65 + 0.55 * np.clip((t - onset_h) / max(1.0, fail_h - onset_h), 0.0, 1.0), 0.0)
            damage = np.clip(base_d * ramp, 0.0, 1.2)
        else:
            damage = degradation_curve(
                t,
                onset_h=onset_h,
                fail_h=fail_h,
                shape="load_driven" if regime == "load_ood_high" else "power",
                exponent=float(rng.uniform(1.15, 2.15)),
                load=load,
                ambient=ambient_temp,
            )

        fault_label = "+".join(modes)
        for m in modes:
            signals = apply_pump_fault_effects(signals, m, damage, rng=rng)

    timestamps = pd.date_range(start, periods=n, freq="min")
    telemetry = pd.DataFrame(
        {
            "timestamp": timestamps,
            "load": load,
            "ambient_temp": ambient_temp,
            **signals,
        }
    )
    truth = pd.DataFrame(
        {
            "timestamp": timestamps,
            "damage": damage,
            "fault": fault_label,
            "failed": damage >= 1.0,
        }
    )
    return telemetry, truth


def math_sqrt_var(noise_mult: float) -> float:
    """Compute additional std multiplier so total std matches `noise_mult * sigma0`."""
    return float(np.sqrt(max(0.0, float(noise_mult) ** 2 - 1.0)))
