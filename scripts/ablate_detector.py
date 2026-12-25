"""ARL calibration and detector ablation: Legacy L2 energy vs Ledoit-Wolf Mahalanobis + EWMA/CUSUM."""

from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import numpy as np
import pandas as pd

from twinforge import Engine
from twinforge.anomaly.detector import calibrate_arl
from twinforge.evaluate import detection
from twinforge.profile import load_profile
from twinforge.simulate import generate_pump, run_scenario
from twinforge.state.baseline import Baseline


NONFAULT_SCENARIOS: tuple[str, ...] = (
    "normal_operation",
    "high_load_normal",
    "sensor_stuck",
    "sensor_dropout",
    "sensor_drift",
)

HELD_OUT_FAULTS: list[tuple[int, str, str]] = [
    (202, "bearing_wear", "bearing"),
    (203, "cavitation", "impeller"),
    (204, "overheating", "motor"),
    (205, "seal_leakage", "mechanical_seal"),
    (206, "suction_blockage", "suction_line"),
    (207, "shaft_misalignment", "shaft"),
    (208, "coupling_looseness", "coupling"),
    (209, "volute_erosion", "volute_casing"),
    (210, "wear_ring_clearance", "wear_rings"),
]

SLOW_FAULTS = {"coupling_looseness", "volute_erosion", "wear_ring_clearance"}


def _evaluate_method(method: str, base_profile: dict[str, Any], chunk: int = 15) -> dict[str, Any]:
    prof = deepcopy(base_profile)
    prof["anomaly"]["method"] = method
    eng = Engine(profile=prof)

    nonfault: dict[str, Any] = {}
    total_nf_fp = 0
    total_nf_steps = 0
    for sc in NONFAULT_SCENARIOS:
        df, _ = run_scenario(sc, hours=48, seed=101)
        eng.reset()
        alarms = 0
        steps = 0
        for i in range(0, len(df), chunk):
            part = df.iloc[i : i + chunk]
            snap = eng.ingest(part.to_dict("records"))
            alerted = any(c["alert"] for c in snap["components"].values())
            if alerted:
                alarms += len(part)
            steps += len(part)
        far = alarms / max(1, steps)
        total_nf_fp += alarms
        total_nf_steps += steps
        nonfault[sc] = {"false_alarm_samples": alarms, "samples": steps, "false_alarm_rate": round(far, 6)}

    faults: dict[str, Any] = {}
    for seed, fault, comp in HELD_OUT_FAULTS:
        df, truth = generate_pump(hours=72, seed=seed, fault=fault, onset_h=24, fail_h=66)
        eng.reset()
        alarm_seq: list[bool] = []
        first_alert_min: int | None = None
        onset_min = int(round(24.0 * 60.0))
        damage_005_min = int(np.argmax((truth["damage"] > 0.05).to_numpy()))

        for i in range(0, len(df), chunk):
            part = df.iloc[i : i + chunk]
            snap = eng.ingest(part.to_dict("records"))
            alert_now = bool(snap["components"][comp]["alert"])
            alarm_seq.extend([alert_now] * len(part))
            if first_alert_min is None and alert_now:
                first_alert_min = i + len(part) - 1

        det = detection(alarm_seq, truth["damage"] > 0.05)
        delay_from_onset = (first_alert_min - onset_min) if first_alert_min is not None else None
        faults[fault] = {
            "component": comp,
            "seed": seed,
            "first_alert_min": first_alert_min,
            "fault_onset_min": onset_min,
            "damage_005_min": damage_005_min,
            "delay_from_onset_min": delay_from_onset,
            "delay_from_damage005_min": det.get("delay_min"),
            "precision": det["precision"],
            "recall": det["recall"],
            "f1": det["f1"],
            "false_alarms_per_day": det["false_alarms_per_day"],
        }

    return {
        "method": method,
        "nonfault": nonfault,
        "overall_nonfault_far": round(total_nf_fp / max(1, total_nf_steps), 6),
        "faults": faults,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Calibrate ARL and run detector ablation.")
    parser.add_argument("--chunk", type=int, default=15)
    args = parser.parse_args()

    profile = load_profile()
    baseline = Baseline.load(ROOT / "models")

    # 1. Calibrate ARL on validation healthy + high_load_normal data (seed 101)
    df_norm, _ = run_scenario("normal_operation", hours=72, seed=101)
    df_hl, _ = run_scenario("high_load_normal", hours=72, seed=101)
    resids_val = pd.concat([baseline.residuals(df_norm), baseline.residuals(df_hl)], ignore_index=True)
    arl_report = calibrate_arl(
        resids_val,
        baseline.sigma,
        profile,
        precision_matrix=baseline.precision_matrix,
        cov_signals=baseline.cov_signals,
        covariance_matrix=getattr(baseline, "covariance_matrix", None),
        target_arl_min=float(profile["anomaly"].get("arl_target", 10000)),
    )

    # 2. Run ablation: legacy L2 vs new Mahalanobis+EWMA/CUSUM
    old_res = _evaluate_method("l2_legacy", profile, chunk=args.chunk)
    new_res = _evaluate_method("mahalanobis", profile, chunk=args.chunk)

    comparison_rows: list[dict[str, Any]] = []
    for _, fault, comp in HELD_OUT_FAULTS:
        o = old_res["faults"][fault]
        n = new_res["faults"][fault]
        od = o["delay_from_onset_min"]
        nd = n["delay_from_onset_min"]
        red_pct = round(((od - nd) / od) * 100.0, 2) if (od is not None and nd is not None and od > 0) else None
        comparison_rows.append(
            {
                "fault": fault,
                "component": comp,
                "is_slow_fault": fault in SLOW_FAULTS,
                "old_delay_min": od,
                "new_delay_min": nd,
                "reduction_min": (od - nd) if (od is not None and nd is not None) else None,
                "reduction_pct": red_pct,
                "old_f1": o["f1"],
                "new_f1": n["f1"],
            }
        )

    out_json = {
        "arl_calibration": arl_report,
        "old_detector": old_res,
        "new_detector": new_res,
        "comparison": comparison_rows,
    }

    results_dir = ROOT / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "detector_ablation.json").write_text(json.dumps(out_json, indent=2), encoding="utf-8")

    md_lines = [
        "# Anomaly Detector Ablation (Legacy L2 vs Ledoit-Wolf Mahalanobis + EWMA/CUSUM)",
        "",
        f"- **ARL Calibration Chosen**: `target_false_alarm_rate={arl_report['chosen']['target_false_alarm_rate']}`, "
        f"`ewma_alpha={arl_report['chosen']['ewma_alpha']}`, `persist={arl_report['chosen']['persist']}`, "
        f"`empirical_arl0={arl_report['chosen']['empirical_arl0']}`, `false_alarms={arl_report['chosen']['false_alarms']}`",
        f"- **Non-fault False-Alarm Rate**: Old = `{old_res['overall_nonfault_far']}` vs New = `{new_res['overall_nonfault_far']}`",
        "",
        "| Fault | Component | Slow Fault | Old Delay (min) | New Delay (min) | Saved (min) | Reduction (%) | Old F1 | New F1 |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in comparison_rows:
        md_lines.append(
            f"| {r['fault']} | {r['component']} | {'Yes' if r['is_slow_fault'] else 'No'} | "
            f"{r['old_delay_min']} | {r['new_delay_min']} | {r['reduction_min']} | "
            f"{r['reduction_pct']}% | {r['old_f1']:.4f} | {r['new_f1']:.4f} |"
        )
    md_lines.extend(["", "## Non-Fault & Sensor Scenarios False-Alarm Check", "", "| Scenario | Old FAR | New FAR |", "| --- | ---: | ---: |"])
    for sc in NONFAULT_SCENARIOS:
        md_lines.append(
            f"| {sc} | {old_res['nonfault'][sc]['false_alarm_rate']:.6f} | {new_res['nonfault'][sc]['false_alarm_rate']:.6f} |"
        )
    (results_dir / "detector_ablation.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print("\n".join(md_lines))


if __name__ == "__main__":
    main()
