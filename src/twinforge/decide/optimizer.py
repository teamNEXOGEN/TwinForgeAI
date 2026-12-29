"""Maintenance timing optimizer and policy comparator using Monte Carlo failure probabilities."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from ..whatif.scenario import mc_failure_probability_before, sample_failure_times


def optimize_maintenance_timing(
    current_index: float,
    rate_per_h: float | None,
    maintenance_cfg: Mapping[str, Any],
    horizon_h: int = 48,
    step_h: int = 1,
    downtime_planned_h: float = 4.0,
    downtime_failure_h: float = 24.0,
    unavailable_hours: Iterable[int] = (),
    rul_h: float | None = None,
    rul_p20_h: float | None = None,
    rul_low_h: float | None = None,
    rul_high_h: float | None = None,
    risk_in_horizon: float | None = None,
    rul_reason: str | None = None,
    n_draws: int = 1000,
    seed: int = 42,
) -> dict[str, Any]:
    """Search candidate repair hours over `0..horizon_h` to minimize expected total cost.

    Uses conservative P20 RUL (``rul_p20_h`` when available, otherwise ``rul_h``) as the
    decision RUL for repair feasibility and deadline bounds, paired with Monte Carlo
    P(failure before t) sampled from the calibrated RUL forecast distribution.
    Handles ``None`` RUL and ``None`` degradation rate without returning synthetic schedules.
    """
    if horizon_h < 0:
        raise ValueError("horizon_h must be non-negative")
    if step_h <= 0:
        raise ValueError("step_h must be positive")

    lead_time_h = float(maintenance_cfg.get("lead_time_h", 12))
    repair_cost = float(maintenance_cfg.get("repair_cost", 5.0))
    failure_cost = float(maintenance_cfg.get("failure_cost", 50.0))
    blocked = set(int(h) for h in unavailable_hours)

    idx0 = max(0.0, float(current_index or 0.0))
    rate = max(0.0, float(rate_per_h)) if rate_per_h is not None else 0.0
    decision_rul = rul_p20_h if rul_p20_h is not None else rul_h

    if idx0 >= 1.0:
        hours_to_limit = 0.0
    elif decision_rul is not None and float(decision_rul) >= 0.0:
        hours_to_limit = float(decision_rul)
    elif rate > 0.0:
        hours_to_limit = (1.0 - idx0) / rate
    else:
        hours_to_limit = None

    if hours_to_limit is None and idx0 < 0.15:
        reason = rul_reason or "healthy"
        return {
            "optimal_repair_at_h": None,
            "hours_to_limit": None,
            "rul_h": None,
            "rul_reason": reason,
            "expected_cost": None,
            "expected_downtime_h": None,
            "downtime_avoided_h": 0.0,
            "failure_probability_at_repair": 0.0,
            "candidates": [],
            "assumptions": [
                f"repair_cost={repair_cost}, failure_cost={failure_cost}, lead_time_h={lead_time_h}",
                f"no actionable RUL trend ({reason}); preventive repair not scheduled",
            ],
        }

    draws = sample_failure_times(
        current_index=idx0,
        rate_per_h=rate,
        rul_h=rul_h,
        rul_low_h=rul_low_h,
        rul_high_h=rul_high_h,
        risk_in_horizon=risk_in_horizon,
        horizon_h=float(horizon_h),
        n_draws=n_draws,
        seed=seed,
    )

    candidates: list[dict[str, Any]] = []
    for repair_h in range(0, horizon_h + 1, step_h):
        if repair_h in blocked:
            continue

        projected_idx = idx0 + rate * repair_h
        fail_prob = mc_failure_probability_before(
            float(repair_h),
            failure_times=draws,
        )
        failed_before_repair = bool(
            idx0 >= 1.0
            or projected_idx >= 1.0
            or (hours_to_limit is not None and repair_h >= hours_to_limit)
            or fail_prob >= 0.95
        )
        eff_fail_prob = 1.0 if idx0 >= 1.0 else fail_prob

        expected_cost = repair_cost + eff_fail_prob * failure_cost
        expected_downtime = (
            downtime_failure_h
            if projected_idx >= 1.0
            else downtime_planned_h + eff_fail_prob * (downtime_failure_h - downtime_planned_h)
        )
        downtime_avoided = downtime_failure_h - expected_downtime

        candidates.append(
            {
                "repair_at_h": repair_h,
                "projected_index": round(min(projected_idx, 1.5), 4),
                "failed_before_repair": failed_before_repair,
                "failure_probability": round(eff_fail_prob, 4),
                "expected_cost": round(expected_cost, 4),
                "expected_downtime_h": round(expected_downtime, 2),
                "downtime_avoided_h": round(downtime_avoided, 2),
                "within_lead_time": repair_h < lead_time_h,
            }
        )

    if not candidates:
        raise ValueError("no available repair hours outside unavailable_hours")

    # Prefer feasible schedules respecting lead_time unless already critical/imminent.
    if hours_to_limit is None or hours_to_limit > lead_time_h:
        feasible = [c for c in candidates if not c["within_lead_time"]] or candidates
    else:
        feasible = candidates

    best = min(
        feasible,
        key=lambda c: (c["failed_before_repair"], c["expected_cost"], c["repair_at_h"]),
    )

    return {
        "optimal_repair_at_h": best["repair_at_h"],
        "hours_to_limit": round(hours_to_limit, 2) if hours_to_limit is not None else None,
        "decision_rul_h": round(float(decision_rul), 2) if decision_rul is not None else None,
        "decision_rul_quantile": "p20" if rul_p20_h is not None else ("p50" if rul_h is not None else "rate"),
        "expected_cost": best["expected_cost"],
        "expected_downtime_h": best["expected_downtime_h"],
        "downtime_avoided_h": best["downtime_avoided_h"],
        "failure_probability_at_repair": best["failure_probability"],
        "candidates": candidates,
        "assumptions": [
            f"repair_cost={repair_cost}, failure_cost={failure_cost}, lead_time_h={lead_time_h}",
            f"planned_downtime_h={downtime_planned_h}, failure_downtime_h={downtime_failure_h}",
            "decision RUL uses conservative P20 quantile (rul_p20_h) when available",
            f"P(failure before t) estimated via {int(n_draws)} Monte Carlo trajectories from calibrated RUL distribution",
        ],
    }


def _bootstrap_ci(
    values: Sequence[float],
    *,
    n_resamples: int = 1000,
    seed: int = 42,
) -> dict[str, Any]:
    """Compute mean and 95% percentile bootstrap confidence interval."""
    import numpy as np

    arr = np.asarray([float(v) for v in values if v is not None], dtype=float)
    n = len(arr)
    if n == 0:
        return {"mean": None, "std": None, "ci95_low": None, "ci95_high": None, "n": 0}
    mean = float(np.mean(arr))
    std = float(np.std(arr, ddof=1)) if n > 1 else 0.0
    if n == 1:
        return {"mean": round(mean, 4), "std": 0.0, "ci95_low": round(mean, 4), "ci95_high": round(mean, 4), "n": 1}
    rng = np.random.default_rng(int(seed))
    idx = rng.integers(0, n, size=(int(n_resamples), n))
    means = np.mean(arr[idx], axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return {
        "mean": round(mean, 4),
        "std": round(std, 4),
        "ci95_low": round(float(lo), 4),
        "ci95_high": round(float(hi), 4),
        "n": int(n),
    }


def compare_maintenance_policies(
    episodes: Sequence[Mapping[str, Any]],
    maintenance_cfg: Mapping[str, Any],
    fixed_interval_h: int = 36,
    downtime_planned_h: float = 4.0,
    downtime_failure_h: float = 24.0,
    n_bootstrap: int = 1000,
    bootstrap_seed: int = 42,
) -> dict[str, Any]:
    """Compare run-to-failure, fixed-interval, and predictive maintenance over episodes.

    Each episode mapping must contain:
      - ``episode_id`` / ``fault`` (str)
      - ``horizon_h`` (float)
      - ``true_fail_h`` (float | None): hour asset reaches functional limit, or None if healthy
      - ``predictive_repair_at_h`` (float | None): causal hour when predictive policy completes
        maintenance (trigger_h + optimal_repair_at_h), or None if no maintenance triggered
      - optional ``false_alarm_count`` (int): false-alarm inspection events (healthy or pre-onset)
    """
    if not episodes:
        raise ValueError("episodes must be non-empty")

    inspect_cost = float(maintenance_cfg.get("inspect_cost", 1.0))
    repair_cost = float(maintenance_cfg.get("repair_cost", 5.0))
    failure_cost = float(maintenance_cfg.get("failure_cost", 50.0))
    interval = max(1, int(fixed_interval_h))

    policies = ("run_to_failure", "fixed_interval", "predictive")
    stats: dict[str, dict[str, Any]] = {
        policy: {
            "policy": policy,
            "episodes": 0,
            "faulty_episodes": 0,
            "healthy_episodes": 0,
            "total_cost": 0.0,
            "false_alarm_cost": 0.0,
            "false_alarm_inspections": 0,
            "total_downtime_h": 0.0,
            "unplanned_failures": 0,
            "preventive_repairs": 0,
            "unnecessary_repairs": 0,
            "prevented_failures": 0,
        }
        for policy in policies
    }
    per_ep_cost: dict[str, list[float]] = {p: [] for p in policies}
    per_ep_dt: dict[str, list[float]] = {p: [] for p in policies}
    per_ep_prev: dict[str, list[float]] = {p: [] for p in policies}

    for ep in episodes:
        horizon_h = float(ep.get("horizon_h", 72.0))
        true_fail = ep.get("true_fail_h")
        pred_rep = ep.get("predictive_repair_at_h")
        fa_count = max(0, int(ep.get("false_alarm_count", 0) or 0))
        is_faulty = true_fail is not None and float(true_fail) <= horizon_h

        for pol in stats.values():
            pol["episodes"] += 1
            if is_faulty:
                pol["faulty_episodes"] += 1
            else:
                pol["healthy_episodes"] += 1

        # 1. Run-to-failure
        rtf = stats["run_to_failure"]
        rtf_c, rtf_dt = 0.0, 0.0
        if is_faulty:
            rtf_c += failure_cost
            rtf_dt += downtime_failure_h
            rtf["unplanned_failures"] += 1
            per_ep_prev["run_to_failure"].append(0.0)
        rtf["total_cost"] += rtf_c
        rtf["total_downtime_h"] += rtf_dt
        per_ep_cost["run_to_failure"].append(rtf_c)
        per_ep_dt["run_to_failure"].append(rtf_dt)

        # 2. Fixed-interval preventive maintenance every `interval` hours
        fix = stats["fixed_interval"]
        fix_c, fix_dt = 0.0, 0.0
        if is_faulty:
            fail_h = float(true_fail)
            pms_before = [h for h in range(interval, int(horizon_h) + 1, interval) if h < fail_h]
            if pms_before:
                fix["preventive_repairs"] += 1
                fix["prevented_failures"] += 1
                fix_c += repair_cost
                fix_dt += downtime_planned_h
                per_ep_prev["fixed_interval"].append(1.0)
            else:
                fix["unplanned_failures"] += 1
                fix_c += failure_cost
                fix_dt += downtime_failure_h
                per_ep_prev["fixed_interval"].append(0.0)
        else:
            n_scheduled = int(horizon_h) // interval
            fix["preventive_repairs"] += n_scheduled
            fix["unnecessary_repairs"] += n_scheduled
            fix_c += n_scheduled * repair_cost
            fix_dt += n_scheduled * downtime_planned_h
        fix["total_cost"] += fix_c
        fix["total_downtime_h"] += fix_dt
        per_ep_cost["fixed_interval"].append(fix_c)
        per_ep_dt["fixed_interval"].append(fix_dt)

        # 3. Predictive maintenance (causal online detection + MC RUL optimizer + false-alarm cost)
        prd = stats["predictive"]
        fa_cost = fa_count * inspect_cost
        prd["false_alarm_inspections"] += fa_count
        prd["false_alarm_cost"] += fa_cost
        prd_c, prd_dt = fa_cost, 0.0
        if pred_rep is not None:
            rep_h = float(pred_rep)
            if is_faulty:
                fail_h = float(true_fail)
                if rep_h < fail_h:
                    prd["preventive_repairs"] += 1
                    prd["prevented_failures"] += 1
                    prd_c += repair_cost
                    prd_dt += downtime_planned_h
                    per_ep_prev["predictive"].append(1.0)
                else:
                    prd["unplanned_failures"] += 1
                    prd_c += repair_cost + failure_cost
                    prd_dt += downtime_failure_h
                    per_ep_prev["predictive"].append(0.0)
            else:
                prd["preventive_repairs"] += 1
                prd["unnecessary_repairs"] += 1
                prd_c += repair_cost
                prd_dt += downtime_planned_h
        elif is_faulty:
            prd["unplanned_failures"] += 1
            prd_c += failure_cost
            prd_dt += downtime_failure_h
            per_ep_prev["predictive"].append(0.0)
        prd["total_cost"] += prd_c
        prd["total_downtime_h"] += prd_dt
        per_ep_cost["predictive"].append(prd_c)
        per_ep_dt["predictive"].append(prd_dt)

    table: list[dict[str, Any]] = []
    policies_out: dict[str, dict[str, Any]] = {}
    for name, s in stats.items():
        n = max(1, int(s["episodes"]))
        nf = max(1, int(s["faulty_episodes"]))
        row = {
            **s,
            "total_cost": round(s["total_cost"], 2),
            "false_alarm_cost": round(s["false_alarm_cost"], 2),
            "avg_cost_per_episode": round(s["total_cost"] / n, 2),
            "avg_cost_ci95": _bootstrap_ci(per_ep_cost[name], n_resamples=n_bootstrap, seed=bootstrap_seed),
            "total_downtime_h": round(s["total_downtime_h"], 2),
            "avg_downtime_h": round(s["total_downtime_h"] / n, 2),
            "avg_downtime_ci95": _bootstrap_ci(per_ep_dt[name], n_resamples=n_bootstrap, seed=bootstrap_seed),
            "prevented_failure_rate": round(s["prevented_failures"] / nf, 4),
            "prevented_failure_rate_ci95": _bootstrap_ci(per_ep_prev[name], n_resamples=n_bootstrap, seed=bootstrap_seed),
        }
        policies_out[name] = row
        table.append(row)

    rtf_out = policies_out["run_to_failure"]
    fix_out = policies_out["fixed_interval"]
    prd_out = policies_out["predictive"]

    winner_cost = min(table, key=lambda r: (r["total_cost"], r["total_downtime_h"]))["policy"]
    winner_dt = min(table, key=lambda r: (r["total_downtime_h"], r["total_cost"]))["policy"]

    def _diff(baseline_name: str, baseline_row: dict[str, Any]) -> dict[str, Any]:
        dc = baseline_row["total_cost"] - prd_out["total_cost"]
        ddt = baseline_row["total_downtime_h"] - prd_out["total_downtime_h"]
        paired_cost = [b - p for b, p in zip(per_ep_cost[baseline_name], per_ep_cost["predictive"])]
        paired_dt = [b - p for b, p in zip(per_ep_dt[baseline_name], per_ep_dt["predictive"])]
        return {
            "cost_saved": round(dc, 2),
            "cost_saved_pct": round(100.0 * dc / max(1e-6, baseline_row["total_cost"]), 1),
            "cost_saved_per_episode_ci95": _bootstrap_ci(paired_cost, n_resamples=n_bootstrap, seed=bootstrap_seed),
            "downtime_avoided_h": round(ddt, 2),
            "downtime_avoided_pct": round(100.0 * ddt / max(1e-6, baseline_row["total_downtime_h"]), 1),
            "downtime_avoided_per_episode_ci95": _bootstrap_ci(paired_dt, n_resamples=n_bootstrap, seed=bootstrap_seed),
        }

    return {
        "policies": policies_out,
        "table": table,
        "winner_cost": winner_cost,
        "winner_downtime": winner_dt,
        "savings_vs_run_to_failure": _diff("run_to_failure", rtf_out),
        "savings_vs_fixed_interval": _diff("fixed_interval", fix_out),
        "assumptions": [
            f"inspect_cost={inspect_cost}, repair_cost={repair_cost}, failure_cost={failure_cost}",
            f"planned_downtime_h={downtime_planned_h}, failure_downtime_h={downtime_failure_h}",
            f"fixed_interval schedules preventive maintenance every {interval}h regardless of condition",
            "predictive policy charges inspect_cost for every false-alarm inspection event and repair_cost + planned_downtime for unnecessary repairs",
        ],
    }
