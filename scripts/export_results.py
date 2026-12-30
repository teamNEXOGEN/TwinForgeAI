"""Export A3 what-if metrics and consolidated performance_summary.md."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge import Engine
from twinforge.decide import (
    ACTION_REDUCE_LOAD_AND_REPAIR_NOW,
    ACTION_SCHEDULE_REPAIR,
    compare_maintenance_policies,
    optimize_maintenance_timing,
)
from twinforge.evaluate import (
    build_evaluation_report,
    format_markdown_summary,
    save_json_report,
    save_markdown_report,
    whatif_decision_metrics,
)
from twinforge.simulate import generate_pump
from twinforge.utils import Timer
from twinforge.whatif import compare_scenarios, run_sensitivity


def _benchmark_policies(engine: Engine, seeds: list[int]) -> dict:
    """Compare run-to-failure, fixed-interval, and predictive maintenance over held-out seeds."""
    episodes: list[dict] = []
    maint_cfg = engine.profile["maintenance"]
    # Evaluate balanced fleet across test seeds: healthy baseline + 4 primary progressive faults
    fault_specs = [
        (None, None, None),
        ("bearing_wear", 16, 62),
        ("cavitation", 14, 58),
        ("overheating", 14, 56),
        ("seal_leakage", 16, 60),
    ]
    horizon_h = 72
    for idx, seed in enumerate(seeds):
        fault, onset_h, fail_h = fault_specs[idx % len(fault_specs)]
        df, truth = generate_pump(
            hours=horizon_h,
            seed=seed,
            fault=fault,
            onset_h=onset_h or 0,
            fail_h=fail_h or horizon_h,
            shape="load_driven" if fault == "bearing_wear" else "power",
        )
        # Ground-truth failure hour (used ONLY for post-hoc scoring, never fed to Engine)
        dmg = truth["damage"].to_numpy(dtype=float)
        fail_steps = [i for i, v in enumerate(dmg) if v >= 1.0]
        true_fail_h = (fail_steps[0] / 60.0) if (fault is not None and fail_steps) else None

        engine.reset()
        pred_repair_at_h: float | None = None
        for hour_idx in range(horizon_h):
            sl = df.iloc[hour_idx * 60 : (hour_idx + 1) * 60]
            if sl.empty:
                break
            snap = engine.ingest(sl.to_dict("records"))
            if pred_repair_at_h is None and hour_idx >= 12:
                worst_comp = max(
                    snap["components"].items(),
                    key=lambda kv: kv[1].get("index", 0.0),
                )[0]
                rec = engine.advise(worst_comp)
                if rec["action"] in (ACTION_SCHEDULE_REPAIR, ACTION_REDUCE_LOAD_AND_REPAIR_NOW):
                    opt = rec.get("optimal_schedule") or {}
                    opt_h = opt.get("optimal_repair_at_h")
                    if opt_h is not None:
                        pred_repair_at_h = float(hour_idx + 1) + float(opt_h)
                        break

        episodes.append(
            {
                "episode_id": f"seed_{seed}_{fault or 'healthy'}",
                "seed": seed,
                "fault": fault or "healthy",
                "horizon_h": float(horizon_h),
                "true_fail_h": round(true_fail_h, 2) if true_fail_h is not None else None,
                "predictive_repair_at_h": round(pred_repair_at_h, 2) if pred_repair_at_h is not None else None,
            }
        )

    return compare_maintenance_policies(episodes, maint_cfg, fixed_interval_h=36)


def main() -> None:
    res_dir = ROOT / "results"
    eng = Engine()
    df, truth = generate_pump(
        hours=42, seed=202, fault="bearing_wear", onset_h=18, fail_h=66, shape="load_driven"
    )
    for i in range(0, len(df), 30):
        eng.ingest(df.iloc[i : i + 30].to_dict("records"))

    snap_42 = eng.state.snapshot()
    fc = eng.forecast("bearing")
    with Timer() as elapsed:
        cmp = compare_scenarios(
            snap_42,
            component="bearing",
            rate_per_h=fc["rate_per_h"],
            baseline=eng.baseline,
            profile=eng.profile,
            scenarios={
                "whatif_load_increase": {"load_factor": 1.3},
                "whatif_temperature_rise": {"ambient_delta": 12.0},
                "whatif_delayed_maintenance": {"ambient_delta": 8.0, "repair_at_h": 36},
            },
        )
        sens_load = run_sensitivity(
            snap_42,
            component="bearing",
            rate_per_h=fc["rate_per_h"],
            baseline=eng.baseline,
            profile=eng.profile,
            load_factor=1.3,
            ambient_delta=12.0,
            rul_h=fc.get("rul_h"),
            rul_low_h=fc.get("rul_low_h"),
            rul_high_h=fc.get("rul_high_h"),
            risk0=fc.get("risk_in_horizon"),
        )
    response_ms = elapsed.elapsed_ms

    # Independent counterfactual ground-truth run continuing from hour 42 to 66 for outcome_mae
    df_full, truth_full = generate_pump(
        hours=66, seed=202, fault="bearing_wear", onset_h=18, fail_h=66, shape="load_driven"
    )
    true_future_damage = [
        float(truth_full["damage"].iloc[42 * 60 + h * 60 - 1]) for h in range(1, 21)
    ]
    # True remaining time to failure from hour 42 (evaluation only; never visible to prediction pipeline)
    dmg_after_42 = truth_full["damage"].iloc[42 * 60 :].to_numpy(dtype=float)
    cross_steps = [idx for idx, val in enumerate(dmg_after_42) if val >= 1.0]
    true_fail_remaining_h = float(cross_steps[0] / 60.0) if cross_steps else 24.0

    pred_future_index = cmp["baseline"]["index_path"][1:21]
    opt = optimize_maintenance_timing(
        snap_42["components"]["bearing"]["index"],
        fc["rate_per_h"],
        eng.profile["maintenance"],
        horizon_h=48,
        rul_h=fc.get("rul_h"),
        rul_low_h=fc.get("rul_low_h"),
        rul_high_h=fc.get("rul_high_h"),
        risk_in_horizon=fc.get("risk_in_horizon"),
        rul_reason=fc.get("reason"),
    )
    repair_h = opt["optimal_repair_at_h"]
    failure_occurred = bool(repair_h is None or float(repair_h) >= true_fail_remaining_h)
    decision_m = whatif_decision_metrics(
        predicted_outcome=pred_future_index,
        simulated_outcome=true_future_damage,
        downtime_run_to_failure_h=24.0,
        downtime_planned_h=4.0,
        repair_cost=float(eng.profile["maintenance"]["repair_cost"]),
        failure_cost=float(eng.profile["maintenance"]["failure_cost"]),
        failure_occurred=failure_occurred,
        maintenance_time_h=float(repair_h) if repair_h is not None else None,
        failure_time_h=true_fail_remaining_h,
        response_time_ms=response_ms,
    )

    policy_cmp = _benchmark_policies(eng, list(range(201, 211)))

    a3_payload = {
        "comparison": cmp,
        "sensitivity_band": sens_load,
        "optimal_schedule": {k: v for k, v in opt.items() if k != "candidates"},
        "decision_metrics": decision_m,
        "policy_comparison": policy_cmp,
    }
    save_json_report(a3_payload, res_dir / "metrics_a3_whatif.json")

    def _load_opt(name: str) -> dict | None:
        p = res_dir / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() and p.stat().st_size > 0 else None

    report = build_evaluation_report(
        a1_monitoring=_load_opt("metrics_a1_monitoring.json"),
        a2_prediction=_load_opt("metrics_a2_prediction.json"),
        a3_whatif=a3_payload,
        robustness=_load_opt("metrics_robustness.json"),
        latency=_load_opt("latency_benchmark.json"),
        fault_localization=_load_opt("fault_localization_accuracy.json"),
        stress_tests=None,
        metadata={
            "runs": 10,
            "seeds": list(range(201, 211)),
            "tuned_on": "validation (seeds 101..128)",
            "limitations": [
                "Evaluated on synthetic centrifugal pump telemetry with randomized +/-15% run parameters across all 9 pump fault modes.",
                "What-if load^3 and +2%/degC laws are chosen engineering assumptions.",
            ],
        },
    )
    md = format_markdown_summary(report)
    save_markdown_report(md, res_dir / "performance_summary.md")
    print("Exported A3 what-if metrics and performance_summary.md.")


if __name__ == "__main__":
    main()
