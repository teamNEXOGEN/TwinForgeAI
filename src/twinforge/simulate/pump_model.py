"""Centrifugal water pump physical baseline equations (affinity laws and thermal balance)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class PumpParameters:
    """Nominal operating parameters for the simulated centrifugal water pump."""

    rated_rpm: float = 1480.0
    rated_flow_m3h: float = 100.0
    rated_head_bar: float = 6.5
    nominal_suction_bar: float = 2.0
    nominal_current_a: float = 18.0
    no_load_current_a: float = 4.5
    base_vibration_mms: float = 1.1
    base_seal_leak_mlmin: float = 0.4


def affinity_flow(
    rpm: np.ndarray | float,
    load: np.ndarray | float,
    params: PumpParameters = PumpParameters(),
) -> np.ndarray | float:
    """Compute nominal flow rate (m3/h) scaling linearly with RPM and demand load."""
    speed_ratio = np.asarray(rpm, dtype=float) / params.rated_rpm
    flow = params.rated_flow_m3h * speed_ratio * np.asarray(load, dtype=float)
    return float(flow) if np.ndim(rpm) == 0 and np.ndim(load) == 0 else flow


def affinity_discharge_pressure(
    rpm: np.ndarray | float,
    flow_rate: np.ndarray | float,
    suction_pressure: np.ndarray | float,
    params: PumpParameters = PumpParameters(),
) -> np.ndarray | float:
    """Compute discharge pressure (bar) from suction pressure + head ~ N^2 minus friction."""
    speed_ratio = np.asarray(rpm, dtype=float) / params.rated_rpm
    q_ratio = np.asarray(flow_rate, dtype=float) / params.rated_flow_m3h
    shutoff_head = params.rated_head_bar * 1.18
    friction_loss = params.rated_head_bar * 0.18 * (q_ratio ** 2)
    head_bar = np.maximum(0.2, shutoff_head * (speed_ratio ** 2) - friction_loss)
    discharge = np.asarray(suction_pressure, dtype=float) + head_bar
    return (
        float(discharge)
        if np.ndim(rpm) == 0 and np.ndim(flow_rate) == 0 and np.ndim(suction_pressure) == 0
        else discharge
    )


def affinity_hydraulic_power_kw(
    flow_rate_m3h: np.ndarray | float,
    delta_p_bar: np.ndarray | float,
) -> np.ndarray | float:
    """Hydraulic power P_h = Q (m3/s) * dP (Pa) / 1000."""
    q_m3s = np.asarray(flow_rate_m3h, dtype=float) / 3600.0
    dp_pa = np.asarray(delta_p_bar, dtype=float) * 1e5
    power = (q_m3s * dp_pa) / 1000.0
    return float(power) if np.ndim(flow_rate_m3h) == 0 and np.ndim(delta_p_bar) == 0 else power


def simulate_healthy_pump_signals(
    load: np.ndarray,
    ambient_temp: np.ndarray,
    rng: np.random.Generator,
    params: PumpParameters = PumpParameters(),
    rpm_override: np.ndarray | None = None,
) -> dict[str, np.ndarray]:
    """Compute healthy centrifugal pump signals conditioned on load and ambient temperature."""
    n = len(load)
    load_arr = np.asarray(load, dtype=float)
    amb_arr = np.asarray(ambient_temp, dtype=float)

    if rpm_override is not None:
        rpm = np.asarray(rpm_override, dtype=float)
    else:
        rpm = params.rated_rpm * (0.92 + 0.08 * np.clip(load_arr, 0.2, 1.5)) + rng.normal(0.0, 4.0, n)

    suction_pressure = (
        params.nominal_suction_bar
        - 0.15 * np.maximum(0.0, load_arr - 0.7)
        + rng.normal(0.0, 0.03, n)
    )
    flow_rate = affinity_flow(rpm, load_arr, params=params) + rng.normal(0.0, 0.8, n)
    flow_rate = np.maximum(0.0, flow_rate)

    discharge_pressure = affinity_discharge_pressure(
        rpm, flow_rate, suction_pressure, params=params
    ) + rng.normal(0.0, 0.06, n)

    speed_ratio = rpm / params.rated_rpm
    motor_current = (
        params.no_load_current_a
        + (params.nominal_current_a - params.no_load_current_a)
        * (load_arr ** 1.15)
        * (speed_ratio ** 2)
        + rng.normal(0.0, 0.25, n)
    )

    bearing_temp = (
        amb_arr
        + 18.0 * (load_arr ** 1.3)
        + 6.0 * speed_ratio
        + rng.normal(0.0, 0.45, n)
    )
    motor_temp = (
        amb_arr
        + 24.0 * ((motor_current / params.nominal_current_a) ** 1.6)
        + rng.normal(0.0, 0.55, n)
    )
    vibration = (
        params.base_vibration_mms
        + 0.85 * load_arr
        + 0.35 * (speed_ratio ** 2)
        + rng.normal(0.0, 0.08, n)
    )
    seal_leakage = np.maximum(
        0.0,
        params.base_seal_leak_mlmin + 0.15 * load_arr + rng.normal(0.0, 0.05, n),
    )

    return {
        "vibration": vibration,
        "bearing_temp": bearing_temp,
        "motor_temp": motor_temp,
        "suction_pressure": suction_pressure,
        "discharge_pressure": discharge_pressure,
        "flow_rate": flow_rate,
        "rpm": rpm,
        "motor_current": motor_current,
        "seal_leakage": seal_leakage,
    }
