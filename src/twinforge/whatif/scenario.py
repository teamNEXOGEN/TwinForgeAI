"""What-if simulation: unified deterministic + Monte Carlo counterfactual engine."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any
import math

import numpy as np
import pandas as pd

from .acceleration import acceleration_factor, stated_assumptions
from .levers import apply_levers_to_snapshot, validate_levers

SENSITIVITY_LOAD_EXPONENTS: tuple[float, ...] = (2.0, 3.0, 4.0)
SENSITIVITY_AMBIENT_RATES: tuple[float, ...] = (0.01, 0.02, 0.03)
_Z90 = 1.2815515655446004


def _clamp(val: float, lo: float, hi: float) -> float:
    return lo if val < lo else (hi if val > hi else val)


def _logit(p: float) -> float:
    p_c = _clamp(float(p), 1e-5, 1.0 - 1e-5)
    return math.log(p_c / (1.0 - p_c))


def _sigmoid(x: float) -> float:
    if x >= 35.0:
        return 1.0
    if x <= -35.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-x))


def sample_failure_times(
    current_index: float,
    rate_per_h: float | None = None,
    rul_h: float | None = None,
    rul_low_h: float | None = None,
    rul_high_h: float | None = None,
    risk_in_horizon: float | None = None,
    horizon_h: float = 24.0,
    load_factor: float = 1.0,
    ambient_delta: float = 0.0,
    extra_damage: float = 0.0,
    load_exponent: float = 3.0,
    ambient_rate_per_degC: float = 0.02,
    n_draws: int = 1000,
    seed: int = 42,
) -> np.ndarray:
    """Sample Monte Carlo failure times (hours) from the calibrated forecast distribution.

    Uses split-normal quantile matching when ``rul_h`` / ``rul_low_h`` / ``rul_high_h`` are
    available, lognormal rate dispersion when only ``rate_per_h > 0`` is given, or a
    hazard-calibrated distribution when the asset has no positive degradation slope.
    """
    n = max(100, int(n_draws))
    idx0 = max(0.0, float(current_index or 0.0))
    ed = max(0.0, float(extra_damage or 0.0))
    eff_idx0 = min(1.0, idx0 + ed)
    if eff_idx0 >= 1.0:
        return np.zeros(n, dtype=float)

    accel = max(
        1e-4,
        acceleration_factor(
            load_factor=float(load_factor),
            ambient_delta=float(ambient_delta),
            load_exponent=float(load_exponent),
            ambient_rate_per_degC=float(ambient_rate_per_degC),
        ),
    )
    rng = np.random.default_rng(int(seed))
    headroom = (1.0 - eff_idx0) / max(1e-6, 1.0 - min(0.9999, idx0))

    if rul_h is not None and float(rul_h) >= 0.0:
        p50 = max(0.05, float(rul_h))
        p10 = float(rul_low_h) if rul_low_h is not None else max(0.0, 0.72 * p50)
        p90 = float(rul_high_h) if rul_high_h is not None else max(p50 * 1.35, p50 + 2.0)
        p10 = min(p10, p50)
        p90 = max(p90, p50)
        sig_lo = max((p50 - p10) / _Z90, 0.05 * max(p50, 1.0))
        sig_hi = max((p90 - p50) / _Z90, 0.05 * max(p50, 1.0))
        z = rng.standard_normal(n)
        t_base = np.where(z < 0.0, p50 + sig_lo * z, p50 + sig_hi * z)
        t_base = np.clip(t_base, 0.0, 1e5)
        return (t_base * headroom) / accel

    rate = max(0.0, float(rate_per_h)) if rate_per_h is not None else 0.0
    if rate > 0.0:
        rel_sigma = 0.25
        eff_rate = rate * accel
        rates = eff_rate * np.exp(rng.normal(-0.5 * rel_sigma * rel_sigma, rel_sigma, size=n))
        rates = np.clip(rates, 1e-6, None)
        return np.clip((1.0 - eff_idx0) / rates, 0.0, 1e5)

    # No positive slope: calibrate baseline hazard from horizon risk if available.
    h_ref = max(1.0, float(horizon_h))
    if risk_in_horizon is not None and float(risk_in_horizon) > 0.0:
        p_h = _clamp(float(risk_in_horizon), 1e-4, 0.999)
        lam0 = -math.log(max(1e-6, 1.0 - p_h)) / h_ref
        # Apply extra_damage / stress amplification monotonically
        lam = lam0 * accel / max(0.2, headroom)
        if ed > 0.0:
            lam += 0.012 * ed * accel
        return np.clip(rng.exponential(1.0 / max(lam, 1e-9), size=n), 0.0, 1e5)

    if eff_idx0 < 0.15 and accel <= 1.0001 and ed <= 0.0:
        # Healthy with zero stress perturbation: negligible background hazard (~1e-4 / h).
        return np.clip(rng.exponential(1e4, size=n), 0.0, 1e5)

    lam = max(1e-5, (0.002 + 0.015 * eff_idx0 + 0.015 * ed) * accel)
    return np.clip(rng.exponential(1.0 / lam, size=n), 0.0, 1e5)


def mc_failure_probability_before(
    t_h: float,
    current_index: float = 0.0,
    rate_per_h: float | None = None,
    rul_h: float | None = None,
    rul_low_h: float | None = None,
    rul_high_h: float | None = None,
    risk_in_horizon: float | None = None,
    horizon_h: float = 24.0,
    load_factor: float = 1.0,
    ambient_delta: float = 0.0,
    extra_damage: float = 0.0,
    load_exponent: float = 3.0,
    ambient_rate_per_degC: float = 0.02,
    repair_at_h: float | None = None,
    n_draws: int = 1000,
    seed: int = 42,
    failure_times: np.ndarray | None = None,
) -> float:
    """Estimate P(failure before `t_h`) from Monte Carlo failure-time trajectories."""
    draws = (
        failure_times
        if failure_times is not None
        else sample_failure_times(
            current_index=current_index,
            rate_per_h=rate_per_h,
            rul_h=rul_h,
            rul_low_h=rul_low_h,
            rul_high_h=rul_high_h,
            risk_in_horizon=risk_in_horizon,
            horizon_h=horizon_h,
            load_factor=load_factor,
            ambient_delta=ambient_delta,
            extra_damage=extra_damage,
            load_exponent=load_exponent,
            ambient_rate_per_degC=ambient_rate_per_degC,
            n_draws=n_draws,
            seed=seed,
        )
    )
    t_eff = max(0.0, float(t_h))
    if repair_at_h is not None:
        rep = max(0.0, float(repair_at_h))
        if t_eff <= rep:
            return float(np.mean(draws <= t_eff))
        # After successful repair at `repair_at_h`, failure occurs only if it failed prior
        # to repair (plus small residual post-overhaul risk proportional to elapsed post-repair time).
        p_prior = float(np.mean(draws <= rep))
        p_post = min(0.15, 0.02 + 0.002 * max(0.0, t_eff - rep) / 24.0)
        return float(min(1.0, p_prior + (1.0 - p_prior) * p_post))
    return float(np.mean(draws <= t_eff))


def run(
    snapshot: Mapping[str, Any],
    component: str,
    rate_per_h: float,
    baseline: Any,
    profile: Mapping[str, Any],
    load_factor: float = 1.0,
    ambient_delta: float = 0.0,
    extra_damage: float = 0.0,
    repair_at_h: int | None = None,
    hours: int = 48,
    load_exponent: float | None = None,
    ambient_rate_per_degC: float | None = None,
    rul_h: float | None = None,
    rul_low_h: float | None = None,
    rul_high_h: float | None = None,
    n_draws: int = 1000,
    expected_override: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Simulate a copy of the twin state hour by hour for `hours` ahead."""
    levers = validate_levers(
        load_factor=load_factor,
        ambient_delta=ambient_delta,
        extra_damage=extra_damage,
        repair_at_h=repair_at_h,
        hours=hours,
    )
    cfg = profile["whatif"]
    exp_val = float(cfg["load_exponent"] if load_exponent is None else load_exponent)
    amb_rate_val = float(
        cfg["ambient_rate_per_degC"] if ambient_rate_per_degC is None else ambient_rate_per_degC
    )
    modified_snap = apply_levers_to_snapshot(
        snapshot,
        component=component,
        load_factor=levers["load_factor"],
        ambient_delta=levers["ambient_delta"],
        extra_damage=levers["extra_damage"],
    )

    load = float(modified_snap["load"])
    ambient = float(modified_snap["ambient"])
    index0 = float(modified_snap["components"][component]["index"])

    accel = acceleration_factor(
        load_factor=levers["load_factor"],
        ambient_delta=levers["ambient_delta"],
        load_exponent=exp_val,
        ambient_rate_per_degC=amb_rate_val,
    )
    rate = max(float(rate_per_h), 0.0) * accel

    path: list[float] = []
    idx = index0
    rep_h = levers["repair_at_h"]
    for h in range(levers["hours"] + 1):
        if rep_h is not None and h >= rep_h:
            # Repair resets degraded index toward baseline without ever raising a healthy index.
            idx = min(idx, 0.05)
            rate = 0.0
        path.append(round(min(idx, 1.5), 4))
        idx += rate

    crossing = next((h for h, v in enumerate(path) if v >= 1.0), None)
    hours_above_limit = sum(1 for v in path if v >= 1.0)
    if expected_override is not None:
        expected_dict = {k: round(float(v), 2) for k, v in expected_override.items()}
    elif baseline is not None:
        expected = baseline.expected(pd.DataFrame({"load": [load], "ambient": [ambient]})).iloc[0]
        expected_dict = {k: round(float(v), 2) for k, v in expected.items()}
    else:
        expected_dict = {}
    lo, hi = baseline.load_range if baseline is not None else (0.3, 1.25)

    raw_idx0 = float(snapshot.get("components", {}).get(component, {}).get("index", index0))
    t_draws = sample_failure_times(
        current_index=raw_idx0,
        rate_per_h=rate_per_h,
        rul_h=rul_h,
        rul_low_h=rul_low_h,
        rul_high_h=rul_high_h,
        load_factor=levers["load_factor"],
        ambient_delta=levers["ambient_delta"],
        extra_damage=levers["extra_damage"],
        load_exponent=exp_val,
        ambient_rate_per_degC=amb_rate_val,
        n_draws=n_draws,
    )
    p_fail_horizon = mc_failure_probability_before(
        float(levers["hours"]),
        repair_at_h=float(rep_h) if rep_h is not None else None,
        failure_times=t_draws,
    )

    eff_cfg = {
        **dict(cfg),
        "load_exponent": exp_val,
        "ambient_rate_per_degC": amb_rate_val,
    }
    return {
        "component": component,
        "load": round(load, 3),
        "ambient": round(ambient, 2),
        "index_path": path,
        "hours_to_limit": crossing,
        "peak_index": max(path),
        "hours_above_limit": hours_above_limit,
        "failure_probability_horizon": round(p_fail_horizon, 4),
        "acceleration_factor": round(accel, 4),
        "expected_healthy_signals": expected_dict,
        "extrapolating": not (lo <= load <= hi),
        "assumptions": stated_assumptions(
            eff_cfg,
            include_monte_carlo=True,
            n_draws=n_draws,
            maintenance_cfg=profile.get("maintenance"),
        ),
    }


def _evaluate_risk_and_rul(
    base_draws: np.ndarray,
    base_p_raw: float,
    risk0_anchor: float | None,
    idx0: float,
    rate_per_h: float | None,
    rul0: float | None,
    rul_low: float | None,
    rul_high: float | None,
    load_factor: float,
    ambient_delta: float,
    extra_damage: float,
    delay_days: float,
    sensor_fault: str,
    repair_at_h: float | None,
    horizon_h: float,
    load_exponent: float,
    ambient_rate_per_degC: float,
    n_draws: int,
    seed: int,
) -> tuple[Optional_Float, float, float, np.ndarray]:
    """Compute counterfactual median RUL, calibrated MC risk, acceleration, and draws."""
    accel = acceleration_factor(
        load_factor=load_factor,
        ambient_delta=ambient_delta,
        load_exponent=load_exponent,
        ambient_rate_per_degC=ambient_rate_per_degC,
    )
    eff_idx0 = min(1.0, max(0.0, float(idx0) + float(extra_damage)))
    draws = sample_failure_times(
        current_index=idx0,
        rate_per_h=rate_per_h,
        rul_h=rul0,
        rul_low_h=rul_low,
        rul_high_h=rul_high,
        risk_in_horizon=risk0_anchor,
        horizon_h=horizon_h,
        load_factor=load_factor,
        ambient_delta=ambient_delta,
        extra_damage=extra_damage,
        load_exponent=load_exponent,
        ambient_rate_per_degC=ambient_rate_per_degC,
        n_draws=n_draws,
        seed=seed,
    )

    sensor_pen = 0.08 if sensor_fault != "none" else 0.0
    t_eval = float(horizon_h) + max(0.0, float(delay_days)) * 24.0
    is_baseline_levers = (
        abs(load_factor - 1.0) < 1e-9
        and abs(ambient_delta) < 1e-9
        and abs(extra_damage) < 1e-9
        and abs(delay_days) < 1e-9
        and sensor_fault == "none"
        and repair_at_h is None
    )

    p_raw = mc_failure_probability_before(
        t_eval,
        repair_at_h=repair_at_h,
        failure_times=draws,
    )

    # Anchor log-odds to live calibrated `risk0_anchor` when available so baseline matches
    # the dashboard risk identically while preserving strict monotonicity under counterfactuals.
    if is_baseline_levers and risk0_anchor is not None:
        rsk = _clamp(float(risk0_anchor), 0.0, 1.0)
    elif p_raw >= 0.999:
        rsk = _clamp(p_raw + sensor_pen, 0.0, 1.0)
    elif (
        risk0_anchor is not None
        and 0.002 < float(risk0_anchor) < 0.998
        and 0.002 < base_p_raw < 0.998
    ):
        shift = _logit(float(risk0_anchor)) - _logit(base_p_raw)
        rsk = _clamp(_sigmoid(_logit(p_raw) + shift) + sensor_pen, 0.0, 1.0)
    else:
        rsk = _clamp(p_raw + sensor_pen, 0.0, 1.0)

    # Compute modified RUL (median failure time) without inventing numbers for healthy no-trend assets
    has_degrading_signal = (rul0 is not None) or (rate_per_h is not None and float(rate_per_h) > 0.0) or (eff_idx0 >= 0.20)
    med_t = float(np.median(draws))
    if repair_at_h is not None and float(repair_at_h) < med_t:
        rul_mod: float | None = None
    elif eff_idx0 >= 1.0:
        rul_mod = 0.0
    elif rul0 is not None:
        rul_mod = max(0.0, med_t)
    elif has_degrading_signal and (rate_per_h or 0.0) > 0.0:
        rul_mod = max(0.0, med_t)
    else:
        rul_mod = None

    return rul_mod, rsk, accel, draws


Optional_Float = float | None


def run_sensitivity(
    snapshot: Mapping[str, Any],
    component: str,
    rate_per_h: float,
    baseline: Any,
    profile: Mapping[str, Any],
    load_factor: float = 1.0,
    ambient_delta: float = 0.0,
    extra_damage: float = 0.0,
    repair_at_h: float | None = None,
    delay_maintenance_days: float = 0.0,
    sensor_fault: str = "none",
    hours: int = 48,
    rul_h: float | None = None,
    rul_low_h: float | None = None,
    rul_high_h: float | None = None,
    risk0: float | None = None,
    costs: Mapping[str, float] | None = None,
    load_exponents: Sequence[float] = SENSITIVITY_LOAD_EXPONENTS,
    ambient_rates: Sequence[float] = SENSITIVITY_AMBIENT_RATES,
    n_draws: int = 1000,
    seed: int = 42,
) -> dict[str, Any]:
    """Run sensitivity sweep across load_exponent in {2,3,4} x ambient_rate in {0.01,0.02,0.03}."""
    cfg = profile["whatif"]
    maint = profile.get("maintenance", {})
    base_exp = float(cfg.get("load_exponent", 3.0))
    base_amb_rate = float(cfg.get("ambient_rate_per_degC", 0.02))
    horizon_h = float(profile.get("predict", {}).get("horizon_h", 24.0))

    c_map = costs or {}
    planned_dt = float(c_map.get("planned_downtime_hours", 4.0))
    failure_dt = float(c_map.get("failure_downtime_hours", 24.0))
    planned_usd = float(c_map.get("planned_maintenance_usd", maint.get("repair_cost", 5.0)))
    failure_usd = float(c_map.get("failure_usd", maint.get("failure_cost", 50.0)))

    idx0 = float(snapshot.get("components", {}).get(component, {}).get("index", 0.0))
    base_draws = sample_failure_times(
        current_index=idx0,
        rate_per_h=rate_per_h,
        rul_h=rul_h,
        rul_low_h=rul_low_h,
        rul_high_h=rul_high_h,
        risk_in_horizon=risk0,
        horizon_h=horizon_h,
        load_factor=1.0,
        ambient_delta=0.0,
        extra_damage=0.0,
        load_exponent=base_exp,
        ambient_rate_per_degC=base_amb_rate,
        n_draws=n_draws,
        seed=seed,
    )
    base_p_raw = mc_failure_probability_before(horizon_h, failure_times=base_draws)

    # Precompute expected signals once for sensitivity runs
    modified_snap = apply_levers_to_snapshot(
        snapshot,
        component=component,
        load_factor=load_factor,
        ambient_delta=ambient_delta,
        extra_damage=extra_damage,
    )
    load_val = float(modified_snap["load"])
    amb_val = float(modified_snap["ambient"])
    exp_override: dict[str, float] | None = None
    if baseline is not None:
        exp_row = baseline.expected(pd.DataFrame({"load": [load_val], "ambient": [amb_val]})).iloc[0]
        exp_override = {k: float(v) for k, v in exp_row.items()}

    rep_int = int(round(_clamp(float(repair_at_h), 0.0, float(hours)))) if repair_at_h is not None else None
    cases: list[dict[str, Any]] = []
    baseline_case: dict[str, Any] | None = None

    for p_exp in load_exponents:
        for amb_r in ambient_rates:
            rul_m, rsk_m, acc_m, _ = _evaluate_risk_and_rul(
                base_draws=base_draws,
                base_p_raw=base_p_raw,
                risk0_anchor=risk0,
                idx0=idx0,
                rate_per_h=rate_per_h,
                rul0=rul_h,
                rul_low=rul_low_h,
                rul_high=rul_high_h,
                load_factor=load_factor,
                ambient_delta=ambient_delta,
                extra_damage=extra_damage,
                delay_days=delay_maintenance_days,
                sensor_fault=sensor_fault,
                repair_at_h=repair_at_h,
                horizon_h=horizon_h,
                load_exponent=float(p_exp),
                ambient_rate_per_degC=float(amb_r),
                n_draws=n_draws,
                seed=seed,
            )
            dt_m = (1.0 - rsk_m) * planned_dt + rsk_m * failure_dt
            cost_m = (1.0 - rsk_m) * planned_usd + rsk_m * failure_usd

            # Deterministic trajectory peak & limit crossing under (p_exp, amb_r)
            eff_idx0 = float(modified_snap["components"][component]["index"])
            rate_step = max(float(rate_per_h or 0.0), 0.0) * acc_m
            cur_i = eff_idx0
            crossing: int | None = None
            peak_i = eff_idx0
            for h_step in range(hours + 1):
                if rep_int is not None and h_step >= rep_int:
                    cur_i = min(cur_i, 0.05)
                    rate_step = 0.0
                capped = min(cur_i, 1.5)
                if capped > peak_i:
                    peak_i = capped
                if crossing is None and capped >= 1.0:
                    crossing = h_step
                cur_i += rate_step

            entry = {
                "load_exponent": float(p_exp),
                "ambient_rate_per_degC": float(amb_r),
                "acceleration_factor": round(acc_m, 4),
                "hours_to_limit": crossing,
                "peak_index": round(peak_i, 4),
                "rul_hours": round(rul_m, 1) if rul_m is not None else None,
                "risk": round(rsk_m, 3),
                "downtime_hours": round(dt_m, 1),
                "cost_usd": int(round(cost_m)),
            }
            cases.append(entry)
            if abs(float(p_exp) - base_exp) < 1e-6 and abs(float(amb_r) - base_amb_rate) < 1e-6:
                baseline_case = entry

    if baseline_case is None and cases:
        baseline_case = cases[len(cases) // 2]

    def _band(key: str) -> dict[str, Any]:
        vals = [c[key] for c in cases if c[key] is not None]
        b_val = baseline_case[key] if baseline_case is not None else None
        if not vals:
            return {"min": None, "baseline": b_val, "max": None}
        return {"min": min(vals), "baseline": b_val, "max": max(vals)}

    return {
        "load_exponents": [float(x) for x in load_exponents],
        "ambient_rates_per_degC": [float(x) for x in ambient_rates],
        "baseline_params": {"load_exponent": base_exp, "ambient_rate_per_degC": base_amb_rate},
        "risk": _band("risk"),
        "rul_hours": _band("rul_hours"),
        "hours_to_limit": _band("hours_to_limit"),
        "peak_index": _band("peak_index"),
        "downtime_hours": _band("downtime_hours"),
        "cost_usd": _band("cost_usd"),
        "cases": cases,
    }


def simulate_counterfactual(
    snapshot: Mapping[str, Any],
    component: str,
    rate_per_h: float,
    baseline: Any,
    profile: Mapping[str, Any],
    load_delta_pct: float = 0.0,
    ambient_delta_c: float = 0.0,
    delay_maintenance_days: float = 0.0,
    extra_damage_pct: float = 0.0,
    sensor_fault: str = "none",
    repair_at_h: float | None = None,
    rul_h: float | None = None,
    rul_low_h: float | None = None,
    rul_high_h: float | None = None,
    risk0: float | None = None,
    rul_reason_hint: str | None = None,
    costs: Mapping[str, float] | None = None,
    thresholds: Mapping[str, float] | None = None,
    display_component: str | None = None,
    hours: int = 48,
    n_draws: int = 1000,
    seed: int = 42,
) -> dict[str, Any]:
    """Unified counterfactual simulator used across API, UI, and evaluation.

    Computes baseline & modified physical paths, Monte Carlo P(failure before t)
    risk trajectories, per-lever factor attributions, sensitivity bands across
    load_exponent in {2,3,4} and ambient_rate_per_degC in {0.01,0.02,0.03},
    expected costs/downtime, and transparent assumption disclosures.
    """
    cfg = profile["whatif"]
    maint = profile.get("maintenance", {})
    base_exp = float(cfg.get("load_exponent", 3.0))
    base_amb_rate = float(cfg.get("ambient_rate_per_degC", 0.02))
    horizon_h = float(profile.get("predict", {}).get("horizon_h", 24.0))

    load_factor = _clamp(1.0 + float(load_delta_pct) / 100.0, 0.3, 1.5)
    amb_delta = _clamp(float(ambient_delta_c), -15.0, 20.0)
    extra_dmg = _clamp(float(extra_damage_pct) / 100.0, 0.0, 0.8)
    delay_d = max(0.0, float(delay_maintenance_days))
    rep_h = _clamp(float(repair_at_h), 0.0, 336.0) if repair_at_h is not None else None
    rep_int_48 = min(int(hours), int(round(rep_h))) if rep_h is not None else None

    c_map = costs or {}
    planned_dt = float(c_map.get("planned_downtime_hours", 4.0))
    failure_dt = float(c_map.get("failure_downtime_hours", 24.0))
    planned_usd = float(c_map.get("planned_maintenance_usd", maint.get("repair_cost", 5.0)))
    failure_usd = float(c_map.get("failure_usd", maint.get("failure_cost", 50.0)))

    thr_map = thresholds or {}
    crit_thr = float(thr_map.get("critical_risk", 0.65))
    warn_thr = float(thr_map.get("warning_risk", 0.30))

    idx0 = float(snapshot.get("components", {}).get(component, {}).get("index", 0.0))

    # 1. Baseline Monte Carlo draws & baseline evaluation
    base_draws = sample_failure_times(
        current_index=idx0,
        rate_per_h=rate_per_h,
        rul_h=rul_h,
        rul_low_h=rul_low_h,
        rul_high_h=rul_high_h,
        risk_in_horizon=risk0,
        horizon_h=horizon_h,
        load_factor=1.0,
        ambient_delta=0.0,
        extra_damage=0.0,
        load_exponent=base_exp,
        ambient_rate_per_degC=base_amb_rate,
        n_draws=n_draws,
        seed=seed,
    )
    base_p_raw = mc_failure_probability_before(horizon_h, failure_times=base_draws)

    def _run_case(
        lf: float,
        ad: float,
        dd: float,
        ed: float,
        sf: str,
        rh: float | None,
    ) -> tuple[float | None, float, np.ndarray]:
        r_m, rk_m, _, dr_m = _evaluate_risk_and_rul(
            base_draws=base_draws,
            base_p_raw=base_p_raw,
            risk0_anchor=risk0,
            idx0=idx0,
            rate_per_h=rate_per_h,
            rul0=rul_h,
            rul_low=rul_low_h,
            rul_high=rul_high_h,
            load_factor=lf,
            ambient_delta=ad,
            extra_damage=ed,
            delay_days=dd,
            sensor_fault=sf,
            repair_at_h=rh,
            horizon_h=horizon_h,
            load_exponent=base_exp,
            ambient_rate_per_degC=base_amb_rate,
            n_draws=n_draws,
            seed=seed,
        )
        return r_m, rk_m, dr_m

    rul_b_out, risk_b, _ = _run_case(1.0, 0.0, 0.0, 0.0, "none", None)
    # Match baseline reported RUL to live p50 cleanly when zero-lever baseline applies
    if rul_h is not None:
        rul_b_disp: float | None = round(float(rul_h), 1)
    elif rul_b_out is not None:
        rul_b_disp = round(float(rul_b_out), 1)
    else:
        rul_b_disp = None

    rul_m_out, risk_m, mod_draws = _run_case(
        load_factor, amb_delta, delay_d, extra_dmg, sensor_fault, rep_h
    )
    no_change = (
        abs(load_factor - 1.0) < 1e-9
        and abs(amb_delta) < 1e-9
        and abs(delay_d) < 1e-9
        and abs(extra_dmg) < 1e-9
        and sensor_fault == "none"
        and rep_h is None
    )
    if no_change:
        rul_m_disp = rul_b_disp
        risk_m = risk_b
        mod_draws = base_draws
    elif rul_m_out is not None:
        rul_m_disp = round(float(rul_m_out), 1)
    else:
        rul_m_disp = None

    # Physical 48h trajectory via core `run(...)` (pass expected_override=None once for baseline + modified)
    sim_base = run(
        snapshot,
        component=component,
        rate_per_h=rate_per_h,
        baseline=baseline,
        profile=profile,
        hours=hours,
        rul_h=rul_h,
        rul_low_h=rul_low_h,
        rul_high_h=rul_high_h,
        n_draws=n_draws,
    )
    sim_mod = (
        sim_base
        if no_change
        else run(
            snapshot,
            component=component,
            rate_per_h=rate_per_h,
            baseline=baseline,
            profile=profile,
            load_factor=load_factor,
            ambient_delta=amb_delta,
            extra_damage=extra_dmg,
            repair_at_h=rep_int_48,
            hours=hours,
            rul_h=rul_h,
            rul_low_h=rul_low_h,
            rul_high_h=rul_high_h,
            n_draws=n_draws,
        )
    )

    def _pack(rul_val: float | None, rsk: float) -> dict[str, Any]:
        dt = (1.0 - rsk) * planned_dt + rsk * failure_dt
        cost = (1.0 - rsk) * planned_usd + rsk * failure_usd
        return {
            "rul_hours": round(float(rul_val), 1) if rul_val is not None else None,
            "risk": round(float(rsk), 3),
            "downtime_hours": round(dt, 1),
            "cost_usd": int(round(cost)),
        }

    baseline_packed = _pack(rul_b_disp, risk_b)
    result_packed = _pack(rul_m_disp, risk_m)

    # Factor attribution using identical unified Monte Carlo evaluator
    def _factor_risk(lf: float = 1.0, ad: float = 0.0, dd: float = 0.0, ed: float = 0.0, sf: str = "none", rh: float | None = None) -> float:
        return _run_case(lf, ad, dd, ed, sf, rh)[1]

    factors = [
        {"name": "Operating load", "weight": round(_factor_risk(lf=load_factor) - risk_b, 3)},
        {"name": "Ambient temperature", "weight": round(_factor_risk(ad=amb_delta) - risk_b, 3)},
        {"name": "Maintenance delay", "weight": round(_factor_risk(dd=delay_d) - risk_b, 3)},
    ]
    label_comp = display_component or component
    if extra_damage_pct > 0:
        factors.append(
            {
                "name": f"{label_comp} degradation (+{extra_damage_pct:.0f}%)",
                "weight": round(_factor_risk(ed=extra_dmg) - risk_b, 3),
            }
        )
    if sensor_fault != "none":
        factors.append(
            {
                "name": f"Sensor disruption ({sensor_fault})",
                "weight": round(_factor_risk(sf=sensor_fault) - risk_b, 3),
            }
        )
    if rep_h is not None:
        r_norep = _factor_risk(lf=load_factor, ad=amb_delta, dd=delay_d, ed=extra_dmg, sf=sensor_fault, rh=None)
        factors.append(
            {
                "name": f"Planned repair (@ {int(round(rep_h))}h)",
                "weight": round(risk_m - r_norep, 3),
            }
        )

    # 15-day cumulative Monte Carlo probability trajectory P(failure before horizon + d*24)
    # including per-day sensitivity envelope across load_exponent in {2,3,4} x ambient_rate in {0.01,0.02,0.03}.
    shift = (
        _logit(float(risk0)) - _logit(base_p_raw)
        if (risk0 is not None and 0.002 < float(risk0) < 0.998 and 0.002 < base_p_raw < 0.998)
        else 0.0
    )
    sensor_pen = 0.08 if sensor_fault != "none" else 0.0

    def _map_prob(p_raw_val: float, post_repair: bool = False) -> float:
        pen = (0.25 * sensor_pen) if post_repair else sensor_pen
        if post_repair:
            return _clamp(p_raw_val + pen, 0.0, 1.0)
        if p_raw_val >= 0.999:
            return _clamp(p_raw_val + pen, 0.0, 1.0)
        if shift != 0.0:
            return _clamp(_sigmoid(_logit(p_raw_val) + shift) + pen, 0.0, 1.0)
        return _clamp(p_raw_val + pen, 0.0, 1.0)

    sens_draws: list[np.ndarray] = []
    if not no_change:
        for p_exp in SENSITIVITY_LOAD_EXPONENTS:
            for amb_r in SENSITIVITY_AMBIENT_RATES:
                sens_draws.append(
                    sample_failure_times(
                        current_index=idx0,
                        rate_per_h=rate_per_h,
                        rul_h=rul_h,
                        rul_low_h=rul_low_h,
                        rul_high_h=rul_high_h,
                        risk_in_horizon=risk0,
                        horizon_h=horizon_h,
                        load_factor=load_factor,
                        ambient_delta=amb_delta,
                        extra_damage=extra_dmg,
                        load_exponent=float(p_exp),
                        ambient_rate_per_degC=float(amb_r),
                        n_draws=n_draws,
                        seed=seed,
                    )
                )

    traj: list[dict[str, Any]] = []
    for d in range(15):
        t_b = horizon_h + float(d) * 24.0
        pb_raw = mc_failure_probability_before(t_b, failure_times=base_draws)
        if d == 0 and risk0 is not None:
            b_r = _clamp(float(risk0), 0.0, 1.0)
        elif pb_raw >= 0.999:
            b_r = _clamp(pb_raw, 0.0, 1.0)
        elif shift != 0.0:
            b_r = _clamp(_sigmoid(_logit(pb_raw) + shift), 0.0, 1.0)
        else:
            b_r = _clamp(pb_raw, 0.0, 1.0)

        if no_change:
            s_r = b_r
            r_lo = s_r
            r_hi = s_r
        else:
            t_s = horizon_h + (delay_d + float(d)) * 24.0
            post_rep = bool(rep_h is not None and float(d) * 24.0 >= rep_h)
            ps_raw = mc_failure_probability_before(
                t_s,
                repair_at_h=rep_h,
                failure_times=mod_draws,
            )
            s_r = _map_prob(ps_raw, post_repair=post_rep)
            env_vals = [
                _map_prob(
                    mc_failure_probability_before(
                        t_s,
                        repair_at_h=rep_h,
                        failure_times=sd,
                    ),
                    post_repair=post_rep,
                )
                for sd in sens_draws
            ] + [s_r]
            r_lo = min(env_vals)
            r_hi = max(env_vals)

        traj.append(
            {
                "day": d,
                "baseline_risk": round(b_r, 3),
                "scenario_risk": round(s_r, 3),
                "risk_min": round(r_lo, 3),
                "risk_max": round(r_hi, 3),
            }
        )

    # Optimizer cost vs repair time curve under counterfactual conditions
    lead_time_h = float(maint.get("lead_time_h", 12))
    rep_chosen_int = int(round(rep_h)) if rep_h is not None else None
    max_opt_h = max(72, rep_chosen_int if (rep_chosen_int is not None and rep_chosen_int <= 168) else 72)
    cand_hours = sorted(
        set(range(0, 73, 4))
        | ({rep_chosen_int} if rep_chosen_int is not None and rep_chosen_int <= 168 else set())
        | ({max_opt_h} if max_opt_h > 72 else set())
    )
    eff_idx0 = min(1.0, max(0.0, idx0 + extra_dmg))
    curve_points: list[dict[str, Any]] = []
    med_mod_rul = float(np.median(mod_draws)) if eff_idx0 < 1.0 else 0.0
    for h_cand in cand_hours:
        p_fail_c = mc_failure_probability_before(float(h_cand), failure_times=mod_draws)
        eff_p_c = 1.0 if eff_idx0 >= 1.0 else p_fail_c
        exp_cost_c = planned_usd + eff_p_c * failure_usd
        exp_dt_c = planned_dt + eff_p_c * (failure_dt - planned_dt)
        within_lead = float(h_cand) < lead_time_h
        failed_flag = bool(eff_idx0 >= 1.0 or h_cand >= med_mod_rul or eff_p_c >= 0.95)
        curve_points.append(
            {
                "repair_at_h": int(h_cand),
                "expected_cost_usd": int(round(exp_cost_c)),
                "expected_downtime_h": round(exp_dt_c, 1),
                "failure_probability": round(eff_p_c, 4),
                "within_lead_time": within_lead,
                "_failed": failed_flag,
            }
        )

    feasible_pts = (
        [pt for pt in curve_points if not pt["within_lead_time"]]
        if med_mod_rul > lead_time_h
        else curve_points
    ) or curve_points
    opt_pt = min(
        feasible_pts,
        key=lambda pt: (pt["_failed"], pt["expected_cost_usd"], pt["repair_at_h"]),
    )
    for pt in curve_points:
        pt.pop("_failed", None)

    optimizer_curve = {
        "optimal_repair_at_h": int(opt_pt["repair_at_h"]),
        "chosen_repair_at_h": rep_chosen_int,
        "lead_time_h": lead_time_h,
        "points": curve_points,
    }

    sensitivity_band = run_sensitivity(
        snapshot=snapshot,
        component=component,
        rate_per_h=rate_per_h,
        baseline=baseline,
        profile=profile,
        load_factor=load_factor,
        ambient_delta=amb_delta,
        extra_damage=extra_dmg,
        repair_at_h=rep_h,
        delay_maintenance_days=delay_d,
        sensor_fault=sensor_fault,
        hours=hours,
        rul_h=rul_h,
        rul_low_h=rul_low_h,
        rul_high_h=rul_high_h,
        risk0=risk0,
        costs=c_map,
        n_draws=n_draws,
        seed=seed,
    )

    from ..decide.deadline import DEFAULT_SAFETY_MARGIN_H, resolve_action_and_deadline

    if rul_m_disp is not None:
        rul_reason = "degrading"
    elif rep_h is not None:
        rul_reason = "healthy"
    else:
        rul_reason = str(rul_reason_hint or "no_trend")

    if rul_m_disp is None:
        rul_low_cf: float | None = None
    elif no_change and rul_low_h is not None:
        rul_low_cf = float(rul_low_h)
    else:
        rul_low_cf = max(
            0.0,
            min(float(rul_m_disp), float(np.percentile(mod_draws, 10)) - delay_d * 24.0),
        )

    cf_status = (
        "critical"
        if risk_m >= crit_thr
        else ("warning" if risk_m >= warn_thr else "normal")
    )
    safety_margin = float(
        c_map.get("safety_margin_h", maint.get("safety_margin_h", DEFAULT_SAFETY_MARGIN_H))
    )
    resolved = resolve_action_and_deadline(
        component_status=cf_status,
        rul_low_h=rul_low_cf,
        failure_risk=risk_m,
        optimal_repair_at_h=opt_pt["repair_at_h"],
        component=label_comp,
        safety_margin_h=safety_margin,
        warning_risk=warn_thr,
        critical_risk=crit_thr,
        sensor_fault=(sensor_fault != "none" and risk_m < crit_thr),
        sensor_label=f"{sensor_fault} channel on {label_comp}" if sensor_fault != "none" else None,
    )
    rec = resolved["action"]
    act_by_hours = resolved["deadline_hours"]

    dt_avoided = round(max(0.0, failure_dt - result_packed["downtime_hours"]), 1)
    net_savings = int(round(max(0.0, failure_usd - result_packed["cost_usd"])))
    extrap = (
        bool(sim_mod.get("extrapolating", False))
        or abs(float(load_delta_pct)) >= 35.0
        or abs(float(ambient_delta_c)) >= 20.0
    )

    assumptions = stated_assumptions(
        cfg,
        include_monte_carlo=True,
        n_draws=n_draws,
        maintenance_cfg=maint,
    )
    assumptions.append(f"planned_downtime_h={planned_dt}, failure_downtime_h={failure_dt}")

    return {
        "component": component,
        "baseline": baseline_packed,
        "result": result_packed,
        "rul_reason": rul_reason,
        "downtime_avoided_h": dt_avoided,
        "net_savings_usd": net_savings,
        "recommendation": rec,
        "act_by_hours": act_by_hours,
        "factors": factors,
        "trajectory": traj,
        "sensitivity_band": sensitivity_band,
        "optimizer_curve": optimizer_curve,
        "hours_to_limit": sim_mod["hours_to_limit"],
        "peak_index": sim_mod["peak_index"],
        "index_path": sim_mod["index_path"],
        "baseline_sim": sim_base,
        "modified_sim": sim_mod,
        "extrapolating": extrap,
        "assumptions": assumptions,
    }
