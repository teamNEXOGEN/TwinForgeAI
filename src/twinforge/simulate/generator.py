"""Synthetic telemetry generator returning separate (telemetry, truth) DataFrames."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd

from .faults import PUMP_FAULT_MODES, apply_pump_fault_effects, degradation_curve
from .pump_model import PumpParameters, simulate_healthy_pump_signals


DEMO_FAULTS = ("comp_a", "comp_b")


def generate_pump(
    hours: float = 72,
    seed: int = 0,
    fault: str | Sequence[str] | None = None,
    onset_h: float | None = None,
    fail_h: float | None = None,
    start: str = "2027-01-01",
    load_mean: float = 0.7,
    load_amp: float = 0.25,
    ambient_mean: float = 28.0,
    ambient_amp: float = 6.0,
    shape: str = "power",
    repair_h: float | None = None,
    params: PumpParameters = PumpParameters(),
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate centrifugal water pump telemetry and separate ground-truth DataFrames."""
    rng = np.random.default_rng(seed)
    n = int(hours * 60)
    t = np.arange(n, dtype=float) / 60.0

    load = np.clip(
        load_mean + load_amp * np.sin(2 * np.pi * t / 24.0) + rng.normal(0.0, 0.03, n),
        0.2,
        1.45,
    )
    ambient_temp = (
        ambient_mean
        + ambient_amp * np.sin(2 * np.pi * (t - 3.0) / 24.0)
        + rng.normal(0.0, 0.3, n)
    )

    signals = simulate_healthy_pump_signals(load, ambient_temp, rng=rng, params=params)
    damage = np.zeros(n, dtype=float)
    fault_label = "none"

    if fault:
        onset = float(hours * 0.33) if onset_h is None else float(onset_h)
        fail = float(hours * 0.90) if fail_h is None else float(fail_h)
        exponent = float(rng.uniform(1.0, 2.0))
        damage = degradation_curve(
            t,
            onset_h=onset,
            fail_h=fail,
            shape=shape,
            exponent=exponent,
            load=load,
            ambient=ambient_temp,
            repair_h=repair_h,
        )
        modes = [fault] if isinstance(fault, str) else list(fault)
        fault_label = "+".join(modes)
        for mode in modes:
            signals = apply_pump_fault_effects(signals, mode, damage, rng=rng)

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


def generate(
    hours: float = 72,
    seed: int = 0,
    fault: str | Sequence[str] | None = None,
    onset_h: float | None = None,
    fail_h: float | None = None,
    start: str = "2027-01-01",
    asset: str = "auto",
    shape: str = "power",
    load_mean: float = 0.7,
    ambient_mean: float = 28.0,
    repair_h: float | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Synthetic telemetry generator. Returns (telemetry, truth); truth is for evaluation only.

    Supports both the Blueprint Section 10.4 demo profile ('comp_a', 'comp_b') and
    the centrifugal water pump failure modes ('bearing_wear', 'cavitation',
    'overheating', 'seal_leakage').
    """
    is_pump_fault = (
        isinstance(fault, Sequence) and not isinstance(fault, str)
    ) or (isinstance(fault, str) and fault in PUMP_FAULT_MODES)

    if asset == "pump" or (asset == "auto" and is_pump_fault):
        return generate_pump(
            hours=hours,
            seed=seed,
            fault=fault,
            onset_h=onset_h,
            fail_h=fail_h,
            start=start,
            load_mean=load_mean,
            ambient_mean=ambient_mean,
            shape=shape,
            repair_h=repair_h,
        )

    rng = np.random.default_rng(seed)
    n = int(hours * 60)
    t = np.arange(n, dtype=float) / 60.0
    load = np.clip(
        load_mean + 0.25 * np.sin(2 * np.pi * t / 24.0) + rng.normal(0.0, 0.03, n),
        0.2,
        1.2,
    )
    amb = (
        ambient_mean
        + 6.0 * np.sin(2 * np.pi * (t - 3.0) / 24.0)
        + rng.normal(0.0, 0.3, n)
    )
    damage = np.zeros(n, dtype=float)
    if fault:
        if fault not in DEMO_FAULTS:
            raise ValueError(f"Unsupported demo fault '{fault}'; expected {DEMO_FAULTS}")
        onset = float(hours * 0.33) if onset_h is None else float(onset_h)
        fail = float(hours * 0.90) if fail_h is None else float(fail_h)
        exponent = float(rng.uniform(1.0, 2.0))
        damage = degradation_curve(
            t,
            onset_h=onset,
            fail_h=fail,
            shape=shape,
            exponent=exponent,
            load=load,
            ambient=amb,
            repair_h=repair_h,
        )

    a = damage if fault == "comp_a" else 0.0 * damage
    b = damage if fault == "comp_b" else 0.0 * damage
    k = rng.uniform(0.85, 1.15, 4)

    df = pd.DataFrame(
        {
            "timestamp": pd.date_range(start, periods=n, freq="min"),
            "load": load,
            "ambient": amb,
            "a_temp": amb + 35.0 * (load ** 2) + 15.0 * k[0] * a + rng.normal(0.0, 0.8, n),
            "a_vib": 2.0 + 1.5 * load + 3.0 * k[1] * a + rng.normal(0.0, 0.15, n),
            "b_pressure": 6.0 + 2.0 * load - 1.5 * k[2] * b + rng.normal(0.0, 0.08, n),
            "b_temp": amb + 20.0 * load + 12.0 * k[3] * b + rng.normal(0.0, 0.6, n),
        }
    )
    truth = pd.DataFrame(
        {
            "timestamp": df["timestamp"],
            "damage": damage,
            "fault": fault or "none",
            "failed": damage >= 1.0,
        }
    )
    return df, truth
