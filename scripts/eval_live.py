"""Live dashboard-equivalent evaluation and detector window sweep over TwinForgeAdapter."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
import math
import os
from pathlib import Path
import sys
from typing import Any

# Prevent OpenMP thread oversubscription across worker processes.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "Backend" / "backend"
for p in (str(ROOT / "src"), str(ROOT / "Backend"), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import numpy as np

from app.config import Settings, load_settings
from app.core.middleware import LatencyTracker
from app.services.engine_service import EngineService
from app.services.twinforge_adapter import TwinForgeAdapter
from app.storage.db import Database
from app.storage.repository import Repository


CORE_SCENARIOS: tuple[str, ...] = (
    "normal_operation",
    "high_load_normal",
    "bearing_wear",
    "cavitation",
    "overheating",
    "seal_leakage",
    "suction_blockage",
    "shaft_misalignment",
    "coupling_looseness",
    "volute_erosion",
    "wear_ring_clearance",
    "multi_fault",
    "sensor_stuck",
    "sensor_dropout",
    "sensor_drift",
)
TRUE_FAULT_COMPONENTS: dict[str, set[str]] = {
    "bearing_wear": {"bearing"},
    "cavitation": {"impeller"},
    "overheating": {"motor"},
    "seal_leakage": {"mechanical_seal"},
    "suction_blockage": {"suction_line"},
    "shaft_misalignment": {"shaft"},
    "coupling_looseness": {"coupling"},
    "volute_erosion": {"volute_casing"},
    "wear_ring_clearance": {"wear_rings"},
    "multi_fault": {"bearing", "motor"},
}
FAULT_SCENARIOS = set(TRUE_FAULT_COMPONENTS.keys())
A2_PARITY_FAULTS = {"bearing_wear", "cavitation", "overheating", "seal_leakage"}
NON_FAULT_SCENARIOS = {
    "normal_operation",
    "high_load_normal",
    "sensor_stuck",
    "sensor_dropout",
    "sensor_drift",
}


def _mean_ci95(values: list[float]) -> dict[str, float | int | None]:
    vals = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    n = len(vals)
    if n == 0:
        return {"mean": None, "std": None, "ci95_low": None, "ci95_high": None, "n": 0}
    mean = float(np.mean(vals))
    std = float(np.std(vals, ddof=1)) if n > 1 else 0.0
    half = 1.96 * std / math.sqrt(n) if n > 1 else 0.0
    return {
        "mean": round(mean, 4),
        "std": round(std, 4),
        "ci95_low": round(mean - half, 4),
        "ci95_high": round(mean + half, 4),
        "n": n,
    }


def _run_episode(
    *,
    seed: int,
    scenario: str,
    smooth: int | None,
    persist: int | None,
    samples_per_tick: int,
    fault_ticks: int = 100,
    non_fault_ticks: int = 48,
    collect_timeline: bool = False,
) -> dict[str, Any]:
    settings = Settings(
        engine="twinforge",
        db_path=":memory:",
        autostart=False,
        seed=seed,
        samples_per_tick=samples_per_tick,
    )
    db = Database(":memory:")
    repo = Repository(db)
    tracker = LatencyTracker()
    adapter = TwinForgeAdapter(
        seed=seed,
        costs=settings.costs.model_dump(),
        thresholds=settings.thresholds.model_dump(),
        samples_per_tick=samples_per_tick,
        anomaly_smooth=smooth,
        anomaly_persist=persist,
    )
    svc = EngineService(settings, repo, tracker, engine=adapter)
    try:
        timeline: list[dict[str, Any]] = []
        s0 = svc.inject(scenario)
        states = [s0]
        last_running_v2 = adapter.current_v2() if s0.get("pump_state") == "running" else None
        max_steps = (fault_ticks - 1) if scenario in FAULT_SCENARIOS else (non_fault_ticks - 1)
        for _ in range(max_steps):
            st = svc.step()
            states.append(st)
            if st["pump_state"] == "running":
                cur_v2 = adapter.current_v2()
                if (cur_v2.get("diagnosis") or {}).get("verdict") == "asset":
                    last_running_v2 = cur_v2
            if st["pump_state"] == "tripped":
                break

        if collect_timeline:
            for st in states:
                timeline.append({
                    "tick": st["tick"],
                    "twin_hours": st["twin_time"]["hours"],
                    "status": st["status"],
                    "health_index": st.get("health_index"),
                    "risk_24h": st.get("risk_24h"),
                    "pump_state": st["pump_state"],
                    "sensor_fault": bool(st["diagnosis"] and st["diagnosis"].get("sensor_fault")),
                    "failure_mode": st["diagnosis"]["failure_mode"] if st.get("diagnosis") else None,
                    "rul_p50_h": st["rul_hours"]["p50"],
                })

        rows = list(adapter.truth.rows)
        tp = sum(1 for r in rows if r["fault_active"] and r["detected"])
        fp = sum(1 for r in rows if not r["fault_active"] and r["detected"])
        fn = sum(1 for r in rows if r["fault_active"] and not r["detected"])
        tn = sum(1 for r in rows if not r["fault_active"] and not r["detected"])

        m = adapter.metrics()
        rvt = adapter.rul_vs_truth(len(rows) + 10)["summary"]
        asset_alarms = sum(1 for r in rows if r["detected"])
        diag_modes = [
            st["diagnosis"]["failure_mode"]
            for st in states
            if st.get("diagnosis") and not st["diagnosis"].get("sensor_fault") and st["pump_state"] == "running"
        ]
        if scenario == "multi_fault":
            correct_diag = bool(diag_modes and diag_modes[-1] in ("bearing_wear", "overheating"))
        else:
            correct_diag = bool(diag_modes and scenario in FAULT_SCENARIOS and diag_modes[-1] == scenario)

        loc_prec = None
        loc_rec = None
        loc_f1 = None
        pred_primary_comps: list[str] = []
        if scenario in FAULT_SCENARIOS:
            v2_cur = last_running_v2 or adapter.current_v2()
            dx_v2 = v2_cur.get("diagnosis") or {}
            pred_primary_comps = list(dx_v2.get("primary_components") or [])
            p_set = set(pred_primary_comps)
            t_set = TRUE_FAULT_COMPONENTS[scenario]
            tp_c = len(p_set & t_set)
            loc_prec = round(tp_c / len(p_set), 4) if p_set else 0.0
            loc_rec = round(tp_c / len(t_set), 4) if t_set else None
            if loc_prec is not None and loc_rec is not None and (loc_prec + loc_rec) > 0:
                loc_f1 = round(2 * loc_prec * loc_rec / (loc_prec + loc_rec), 4)
            else:
                loc_f1 = 0.0

        return {
            "seed": seed,
            "scenario": scenario,
            "samples": len(rows),
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "asset_alarms": asset_alarms,
            "precision": m["precision"],
            "recall": m["recall"],
            "f1": m["f1"],
            "false_alarm_rate": m["false_alarm_rate"],
            "detection_latency_s": m["detection_latency_s"],
            "warning_lead_time_h": m["warning_lead_time_h"],
            "rul_mae_h": rvt["mae_h"],
            "coverage": rvt["coverage"],
            "correct_diagnosis": correct_diag if scenario in FAULT_SCENARIOS else None,
            "pred_primary_components": pred_primary_comps,
            "loc_precision": loc_prec,
            "loc_recall": loc_rec,
            "loc_f1": loc_f1,
            "timeline": timeline,
        }
    finally:
        db.close()


def _aggregate_episodes(episodes: list[dict[str, Any]]) -> dict[str, Any]:
    by_sc: dict[str, list[dict[str, Any]]] = {sc: [] for sc in CORE_SCENARIOS}
    for ep in episodes:
        by_sc.setdefault(ep["scenario"], []).append(ep)

    per_scenario: dict[str, Any] = {}
    for sc, items in by_sc.items():
        if not items:
            continue
        tp = sum(x["tp"] for x in items)
        fp = sum(x["fp"] for x in items)
        fn = sum(x["fn"] for x in items)
        tn = sum(x["tn"] for x in items)
        prec = round(tp / (tp + fp), 4) if (tp + fp) else None
        rec = round(tp / (tp + fn), 4) if (tp + fn) else None
        f1 = round(2 * prec * rec / (prec + rec), 4) if (prec is not None and rec is not None and (prec + rec)) else None
        far = round(fp / (fp + tn), 4) if (fp + tn) else 0.0
        entry: dict[str, Any] = {
            "precision": prec,
            "recall": rec,
            "f1": f1,
            "false_alarm_rate": far,
            "total_asset_alarms": int(sum(x["asset_alarms"] for x in items)),
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "detection_latency_s": _mean_ci95([x["detection_latency_s"] for x in items]),
            "warning_lead_time_h": _mean_ci95([x["warning_lead_time_h"] for x in items]),
            "rul_mae_h": _mean_ci95([x["rul_mae_h"] for x in items]),
            "coverage": _mean_ci95([x["coverage"] for x in items]),
        }
        if sc in FAULT_SCENARIOS:
            diag_ok = [1.0 if x["correct_diagnosis"] else 0.0 for x in items if x["correct_diagnosis"] is not None]
            entry["diagnosis_accuracy"] = round(float(np.mean(diag_ok)), 4) if diag_ok else None
            lps = [x["loc_precision"] for x in items if x.get("loc_precision") is not None]
            lrs = [x["loc_recall"] for x in items if x.get("loc_recall") is not None]
            lf1s = [x["loc_f1"] for x in items if x.get("loc_f1") is not None]
            entry["localization_precision"] = round(float(np.mean(lps)), 4) if lps else None
            entry["localization_recall"] = round(float(np.mean(lrs)), 4) if lrs else None
            entry["localization_f1"] = round(float(np.mean(lf1s)), 4) if lf1s else None
        per_scenario[sc] = entry

    all_tp = sum(x["tp"] for x in episodes)
    all_fp = sum(x["fp"] for x in episodes)
    all_fn = sum(x["fn"] for x in episodes)
    all_tn = sum(x["tn"] for x in episodes)
    ov_prec = round(all_tp / (all_tp + all_fp), 4) if (all_tp + all_fp) else None
    ov_rec = round(all_tp / (all_tp + all_fn), 4) if (all_tp + all_fn) else None
    ov_f1 = round(2 * ov_prec * ov_rec / (ov_prec + ov_rec), 4) if (ov_prec is not None and ov_rec is not None and (ov_prec + ov_rec)) else None
    ov_far = round(all_fp / (all_fp + all_tn), 4) if (all_fp + all_tn) else 0.0

    nonfault_eps = [x for x in episodes if x["scenario"] in NON_FAULT_SCENARIOS]
    nf_fp = sum(x["fp"] for x in nonfault_eps)
    nf_tn = sum(x["tn"] for x in nonfault_eps)
    nf_far = round(nf_fp / (nf_fp + nf_tn), 6) if (nf_fp + nf_tn) else 0.0

    fault_eps = [x for x in episodes if x["scenario"] in FAULT_SCENARIOS]
    from twinforge.evaluate import fault_localization_precision_recall
    loc_summary = fault_localization_precision_recall(
        [x.get("pred_primary_components", []) for x in fault_eps],
        [TRUE_FAULT_COMPONENTS[x["scenario"]] for x in fault_eps],
        run_labels=[f"{x['scenario']}#{x['seed']}" for x in fault_eps],
    )
    return {
        "overall": {
            "precision": ov_prec,
            "recall": ov_rec,
            "f1": ov_f1,
            "false_alarm_rate": ov_far,
            "nonfault_false_alarm_rate": nf_far,
            "preonset_false_positives": int(sum(x["fp"] for x in fault_eps)),
            "sensor_disruption_asset_alarms": int(
                sum(x["asset_alarms"] for x in episodes if x["scenario"].startswith("sensor_"))
            ),
            "localization_precision": loc_summary["micro_precision"],
            "localization_recall": loc_summary["micro_recall"],
            "localization_f1": loc_summary["micro_f1"],
            "localization_exact_match": loc_summary["exact_match_accuracy"],
            "detection_latency_s": _mean_ci95([x["detection_latency_s"] for x in fault_eps]),
            "warning_lead_time_h": _mean_ci95([x["warning_lead_time_h"] for x in fault_eps]),
            "rul_mae_h": _mean_ci95([x["rul_mae_h"] for x in fault_eps]),
            "coverage": _mean_ci95([x["coverage"] for x in fault_eps]),
        },
        "per_scenario": per_scenario,
    }


def run_suite(
    *,
    seeds: list[int],
    smooth: int | None,
    persist: int | None,
    samples_per_tick: int,
    workers: int = 6,
    collect_timelines: bool = False,
    fault_ticks: int = 100,
    non_fault_ticks: int = 48,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    jobs = [(seed, sc) for seed in seeds for sc in CORE_SCENARIOS]
    results: list[dict[str, Any]] = []
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futs = [
                pool.submit(
                    _run_episode,
                    seed=seed,
                    scenario=sc,
                    smooth=smooth,
                    persist=persist,
                    samples_per_tick=samples_per_tick,
                    fault_ticks=fault_ticks,
                    non_fault_ticks=non_fault_ticks,
                    collect_timeline=collect_timelines and seed == seeds[0],
                )
                for seed, sc in jobs
            ]
            for fut in as_completed(futs):
                results.append(fut.result())
    else:
        for seed, sc in jobs:
            results.append(
                _run_episode(
                    seed=seed,
                    scenario=sc,
                    smooth=smooth,
                    persist=persist,
                    samples_per_tick=samples_per_tick,
                    fault_ticks=fault_ticks,
                    non_fault_ticks=non_fault_ticks,
                    collect_timeline=collect_timelines and seed == seeds[0],
                )
            )
    results.sort(key=lambda r: (r["seed"], CORE_SCENARIOS.index(r["scenario"])))
    agg = _aggregate_episodes(results)
    timelines = [
        {"seed": r["seed"], "scenario": r["scenario"], "timeline": r["timeline"]}
        for r in results
        if r["timeline"]
    ]
    return agg, timelines


def run_window_sweep(
    *,
    val_seeds: list[int],
    samples_per_tick: int,
    workers: int = 6,
) -> dict[str, Any]:
    smooth_grid = (6, 10, 15)
    persist_grid = (4, 7, 10)
    rows: list[dict[str, Any]] = []
    for smooth in smooth_grid:
        for persist in persist_grid:
            agg, _ = run_suite(
                seeds=val_seeds,
                smooth=smooth,
                persist=persist,
                samples_per_tick=samples_per_tick,
                workers=workers,
                collect_timelines=False,
                fault_ticks=50,
                non_fault_ticks=48,
            )
            ov = agg["overall"]
            lat_mean = ov["detection_latency_s"]["mean"]
            rows.append({
                "smooth": smooth,
                "persist": persist,
                "false_alarm_rate_total": ov["false_alarm_rate"],
                "false_alarm_rate_nonfault": ov["nonfault_false_alarm_rate"],
                "normal_far": agg["per_scenario"]["normal_operation"]["false_alarm_rate"],
                "high_load_far": agg["per_scenario"]["high_load_normal"]["false_alarm_rate"],
                "sensor_alarms": ov["sensor_disruption_asset_alarms"],
                "preonset_fp": ov["preonset_false_positives"],
                "precision": ov["precision"],
                "recall": ov["recall"],
                "f1": ov["f1"],
                "detection_latency_s": lat_mean,
            })

    zero_far = [
        r for r in rows
        if r["false_alarm_rate_total"] == 0.0 and r["false_alarm_rate_nonfault"] == 0.0 and r["sensor_alarms"] == 0
    ]
    pool = zero_far if zero_far else sorted(rows, key=lambda r: (r["false_alarm_rate_total"], r["detection_latency_s"] or 1e9))
    chosen = min(
        pool,
        key=lambda r: (
            r["detection_latency_s"] if r["detection_latency_s"] is not None else 1e9,
            -(r["f1"] or 0.0),
            r["smooth"],
            r["persist"],
        ),
    )
    return {
        "validation_seeds": val_seeds,
        "samples_per_tick": samples_per_tick,
        "sweep": rows,
        "chosen": chosen,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Live TwinForgeAdapter evaluation and window sweep.")
    parser.add_argument("--sweep", action="store_true", help="Sweep smooth {6,10,15} x persist {4,7,10} on validation seeds.")
    parser.add_argument("--val-seeds", type=int, nargs="+", default=[101, 102, 103, 104, 105])
    parser.add_argument("--test-seeds", type=int, nargs="+", default=[201, 202, 203, 204, 205, 206, 207, 208, 209, 210])
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--smooth", type=int, default=None, help="Optional override for smooth window.")
    parser.add_argument("--persist", type=int, default=None, help="Optional override for persist window.")
    args = parser.parse_args()

    settings = load_settings()
    results_dir = ROOT / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    if args.sweep:
        sweep_out = run_window_sweep(
            val_seeds=args.val_seeds,
            samples_per_tick=settings.samples_per_tick,
            workers=args.workers,
        )
        out_path = results_dir / "live_window_sweep.json"
        out_path.write_text(json.dumps(sweep_out, indent=2), encoding="utf-8")
        print(json.dumps(sweep_out, indent=2))
        return

    agg, timelines = run_suite(
        seeds=args.test_seeds,
        smooth=args.smooth,
        persist=args.persist,
        samples_per_tick=settings.samples_per_tick,
        workers=args.workers,
        collect_timelines=True,
    )

    off_a1 = json.loads((results_dir / "metrics_a1_monitoring.json").read_text(encoding="utf-8"))
    off_a2 = json.loads((results_dir / "metrics_a2_prediction.json").read_text(encoding="utf-8"))

    offline_comparison = {
        fault: {
            "offline_mae_h": off_a2[fault]["mae"],
            "offline_coverage": off_a2[fault]["coverage"],
            "offline_precision": off_a1[fault]["precision"],
            "offline_recall": off_a1[fault]["recall"],
            "offline_delay_s": round(float(off_a1[fault]["delay_min"]) * 60.0, 1),
            "live_mae_h": agg["per_scenario"][fault]["rul_mae_h"],
            "live_coverage": agg["per_scenario"][fault]["coverage"],
            "live_precision": agg["per_scenario"][fault]["precision"],
            "live_recall": agg["per_scenario"][fault]["recall"],
            "live_delay_s": agg["per_scenario"][fault]["detection_latency_s"],
        }
        for fault in sorted(A2_PARITY_FAULTS)
    }

    metrics_payload = {
        "test_seeds": args.test_seeds,
        "samples_per_tick": settings.samples_per_tick,
        "smooth": args.smooth,
        "persist": args.persist,
        **agg,
        "offline_comparison": offline_comparison,
    }
    (results_dir / "live_metrics.json").write_text(json.dumps(metrics_payload, indent=2), encoding="utf-8")
    (results_dir / "live_timelines.json").write_text(json.dumps(timelines, indent=2), encoding="utf-8")
    print(json.dumps(metrics_payload["overall"], indent=2))
    print(json.dumps(offline_comparison, indent=2))


if __name__ == "__main__":
    main()
