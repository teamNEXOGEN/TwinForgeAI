"""Held-out evaluation comparing pipeline outputs against ground truth on unused seeds."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import numpy as np

from twinforge import Engine
from twinforge.evaluate import (
    brier_score,
    detection,
    detection_lead_time,
    evaluate_rul,
    expected_calibration_error,
    fault_localization_accuracy,
    save_json_report,
)
from twinforge.simulate import generate_pump
from twinforge.utils import configure_logging


HELD_OUT_CASES: list[tuple[int, str | None, str]] = [
    (201, None, "bearing"),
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


def main() -> None:
    parser = argparse.ArgumentParser(description="Run held-out evaluation against ground truth.")
    parser.add_argument("--hours", type=float, default=72.0)
    parser.add_argument("--chunk", type=int, default=15)
    parser.add_argument("--save", action="store_true", help="Write metrics JSONs to results/.")
    args = parser.parse_args()

    logger = configure_logging("INFO", log_file=ROOT / "logs" / "aiml" / "heldout_eval.log")
    engine = Engine()

    a1_results = {}
    a2_results = {}
    pred_sources = []
    true_sources = []
    detected_flags = []

    for seed, fault, comp in HELD_OUT_CASES:
        df, truth = generate_pump(hours=args.hours, seed=seed, fault=fault, onset_h=24, fail_h=66)
        engine.reset()
        alarm_seq = []
        pred_ruls, true_ruls, low_ruls, high_ruls = [], [], [], []
        risk_probs, risk_outcomes = [], []
        warn_hours = []

        fail_idx = int(np.argmax(truth["failed"].to_numpy())) if truth["failed"].any() else len(df) - 1
        fail_h = fail_idx / 60.0

        for i in range(0, len(df), args.chunk):
            part = df.iloc[i : i + args.chunk]
            snap = engine.ingest(part.to_dict("records"))
            alarm_seq.extend([snap["components"][comp]["alert"]] * len(part))
            if fault is not None and i % 180 == 0:
                fc = engine.forecast(comp)
                now_h = (i + len(part) - 1) / 60.0
                if fc["status"] == "degrading" and now_h < fail_h:
                    rem_h = max(0.0, fail_h - now_h)
                    pred_ruls.append(fc["rul_h"])
                    low_ruls.append(fc["rul_low_h"])
                    high_ruls.append(fc["rul_high_h"])
                    true_ruls.append(rem_h)
                    risk_probs.append(fc["risk_in_horizon"])
                    risk_outcomes.append(1 if rem_h <= 24.0 else 0)
                    warn_hours.append(now_h)

        det = detection(alarm_seq, truth["damage"] > 0.05)
        case_name = fault or "healthy"
        a1_results[case_name] = det

        if fault is not None:
            diag = engine.diagnose()
            pred_sources.append(diag.get("likely_source"))
            true_sources.append(comp)
            detected_flags.append(any(alarm_seq))

            rul_stats = evaluate_rul(pred_ruls, true_ruls, low_ruls, high_ruls, split_hours=20.0)
            lt = detection_lead_time(
                warn_hours[0] if warn_hours else None,
                fail_h,
                maintenance_lead_time_h=float(engine.profile["maintenance"]["lead_time_h"]),
            )
            a2_results[case_name] = {
                **rul_stats,
                "lead_time_h": lt["lead_time_h"],
                "actionable": lt["actionable"],
                "brier_score": brier_score(risk_probs, risk_outcomes) if risk_probs else None,
                "ece": expected_calibration_error(risk_probs, risk_outcomes, n_bins=5) if risk_probs else None,
                "missed_failure_rate": 0.0 if warn_hours else 1.0,
            }

        logger.info("seed=%d fault=%s det=%s", seed, case_name, det)
        print(f"seed={seed} fault={case_name:14s} det={det}")

    loc = fault_localization_accuracy(pred_sources, true_sources, detected_flags)
    print("Localization:", loc)

    if args.save:
        res_dir = ROOT / "results"
        save_json_report(a1_results, res_dir / "metrics_a1_monitoring.json")
        save_json_report(a2_results, res_dir / "metrics_a2_prediction.json")
        save_json_report(loc, res_dir / "fault_localization_accuracy.json")
        logger.info("Saved evaluation JSON reports to %s", res_dir)


if __name__ == "__main__":
    main()
