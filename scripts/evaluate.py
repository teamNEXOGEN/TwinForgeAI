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
from twinforge.anomaly import DiagnosisHysteresis, diagnose_fault
from twinforge.evaluate import (
    brier_score,
    detection,
    detection_lead_time,
    evaluate_rul,
    expected_calibration_error,
    fault_localization_accuracy,
    fault_localization_precision_recall,
    reliability_bins,
    save_json_report,
)
from twinforge.simulate import generate_pump
from twinforge.utils import configure_logging


HELD_OUT_CASES: list[tuple[int, str | list[str] | None, str | set[str], str]] = [
    (201, None, set(), "healthy"),
    (202, "bearing_wear", "bearing", "bearing_wear"),
    (203, "cavitation", "impeller", "cavitation"),
    (204, "overheating", "motor", "overheating"),
    (205, "seal_leakage", "mechanical_seal", "seal_leakage"),
    (206, "suction_blockage", "suction_line", "suction_blockage"),
    (207, "shaft_misalignment", "shaft", "shaft_misalignment"),
    (208, "coupling_looseness", "coupling", "coupling_looseness"),
    (209, "volute_erosion", "volute_casing", "volute_erosion"),
    (210, "wear_ring_clearance", "wear_rings", "wear_ring_clearance"),
    (211, ["bearing_wear", "overheating"], {"bearing", "motor"}, "multi_fault"),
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
    pred_comp_sets = []
    true_comp_sets = []
    loc_labels = []
    loc_det_flags = []

    for seed, fault, comp, case_name in HELD_OUT_CASES:
        df, truth = generate_pump(hours=args.hours, seed=seed, fault=fault, onset_h=24, fail_h=66)
        engine.reset()
        alarm_seq = []
        pred_ruls, true_ruls, low_ruls, high_ruls = [], [], [], []
        risk_probs, risk_outcomes = [], []
        warn_hours = []
        true_set = {comp} if isinstance(comp, str) else set(comp)
        primary_eval_comp = next(iter(sorted(true_set))) if true_set else "bearing"

        fail_idx = int(np.argmax(truth["failed"].to_numpy())) if truth["failed"].any() else len(df) - 1
        fail_h = fail_idx / 60.0

        for i in range(0, len(df), args.chunk):
            part = df.iloc[i : i + args.chunk]
            snap = engine.ingest(part.to_dict("records"))
            alarm_seq.extend([snap["components"][primary_eval_comp]["alert"]] * len(part))
            if fault is not None and i % 60 == 0:
                fc = engine.forecast(primary_eval_comp)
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
        a1_results[case_name] = det

        if fault is not None:
            diag = engine.diagnose()
            pred_prim = list(diag.get("primary_components") or ([diag["likely_source"]] if diag.get("likely_source") else []))
            pred_comp_sets.append(pred_prim)
            true_comp_sets.append(true_set)
            loc_labels.append(case_name)
            loc_det_flags.append(any(alarm_seq))

            if isinstance(fault, str) and isinstance(comp, str):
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
        print(f"seed={seed} fault={case_name:20s} det={det}")

    loc_single = fault_localization_accuracy(pred_sources, true_sources, detected_flags)
    loc_pr = fault_localization_precision_recall(pred_comp_sets, true_comp_sets, loc_det_flags, loc_labels)
    loc = {**loc_single, **loc_pr}
    print("Localization (all 9 faults + multi_fault):", loc)

    # Classifier calibration (Brier & reliability bins), hysteresis flips, and open-set check on held-out seeds
    clf = engine.fault_classifier
    diag_eval: dict[str, object] = {}
    if clf is not None and clf.is_fitted:
        raw_top_probs: list[float] = []
        cal_top_probs: list[float] = []
        top_correct: list[int] = []
        stability: dict[str, dict[str, object]] = {}

        for idx, (seed, fault, comp, _case_name) in enumerate(HELD_OUT_CASES):
            if fault is None or not isinstance(fault, str):
                continue
            df_h, truth_h = generate_pump(hours=36.0, seed=seed + 20, fault=fault, onset_h=6.0, fail_h=30.0)
            clean_h, _ = engine.baseline.residuals(df_h), None
            # Run stateful Engine vs stateless raw diagnosis to verify <=5 tick lag & 0 early flips
            engine.reset()
            raw_hyst_free_seq: list[tuple[int, str | None]] = []
            hyst_seq: list[tuple[int, str | None]] = []
            for tick in range(1, min(len(df_h) // 30 + 1, 55)):
                part = df_h.iloc[(tick - 1) * 30 : tick * 30]
                engine.ingest(part.to_dict("records"))
                dx = engine.latest_diagnosis or {}
                if dx.get("status") in ("alert", "sensor_fault") and dx.get("likely_failure_mode"):
                    hyst_seq.append((tick, dx.get("likely_failure_mode")))
                raw_snap = engine.state.snapshot()
                act = [c for c, s in raw_snap["components"].items() if s["alert"]]
                raw_dx = diagnose_fault(
                    active_components=act,
                    signed_z=engine.latest_signed_z,
                    profile=engine.profile,
                    quality_flags=engine.latest_flags,
                    classifier=clf,
                    z_std=engine.latest_z_std,
                    drift_signals=engine.latest_drift_signals,
                    hysteresis=None,
                )
                if raw_dx.get("status") == "alert" and raw_dx.get("likely_failure_mode"):
                    raw_hyst_free_seq.append((tick, raw_dx.get("likely_failure_mode")))

                dmg_val = float(truth_h["damage"].iloc[tick * 30 - 1])
                if dmg_val >= 0.08:
                    feats = clf.predict_proba_dict(engine.latest_signed_z)
                    # Extract raw probabilities for Brier comparison
                    from twinforge.anomaly.classifier import extract_fault_features

                    vec = extract_fault_features(engine.latest_signed_z).reshape(1, -1)
                    raw_p = clf.model.predict_proba(vec)[0]
                    raw_dict = {c: float(p) for c, p in zip(clf.classes_, raw_p)}
                    top_cls = max(feats, key=feats.get)
                    cal_top_probs.append(float(feats[top_cls]))
                    raw_top_probs.append(float(raw_dict[top_cls]))
                    top_correct.append(1 if top_cls == fault else 0)

            first20 = [m for _, m in hyst_seq[:20]]
            flips = sum(1 for a, b in zip(first20, first20[1:]) if a != b)
            t_raw = next((t for t, m in raw_hyst_free_seq if m == fault), None)
            t_hyst = next((t for t, m in hyst_seq if m == fault), None)
            lag = (t_hyst - t_raw) if (t_raw is not None and t_hyst is not None) else 0
            stability[fault] = {
                "first_raw_tick": t_raw,
                "first_hysteresis_tick": t_hyst,
                "delay_ticks": lag,
                "flips_in_first_20": flips,
                "first_mode": first20[0] if first20 else None,
            }

        raw_brier = brier_score(raw_top_probs, top_correct) if raw_top_probs else None
        cal_brier = brier_score(cal_top_probs, top_correct) if cal_top_probs else None
        cal_ece = expected_calibration_error(cal_top_probs, top_correct, n_bins=5) if cal_top_probs else None
        bins = reliability_bins(cal_top_probs, top_correct, n_bins=5) if cal_top_probs else []

        # Synthetic unseen fault open-set test
        unseen_z = {
            "vibration": -6.0,
            "bearing_temp": -5.5,
            "motor_temp": -6.2,
            "suction_pressure": 5.8,
            "discharge_pressure": 6.1,
            "flow_rate": 5.4,
            "rpm": 4.2,
            "motor_current": -5.1,
            "seal_leakage": -2.0,
        }
        unseen_dx = diagnose_fault(
            active_components=["bearing", "impeller"],
            signed_z=unseen_z,
            profile=engine.profile,
            quality_flags={s: "ok" for s in unseen_z},
            classifier=clf,
        )
        diag_eval = {
            "temperature": clf.temperature_,
            "heldout_samples": len(cal_top_probs),
            "top_class_brier_raw": round(raw_brier, 5) if raw_brier is not None else None,
            "top_class_brier_calibrated": round(cal_brier, 5) if cal_brier is not None else None,
            "ece": round(cal_ece, 5) if cal_ece is not None else None,
            "reliability_bins": bins,
            "per_fault_hysteresis": stability,
            "unseen_fault_check": {
                "likely_failure_mode": unseen_dx.get("likely_failure_mode"),
                "open_set": unseen_dx.get("open_set"),
                "mahalanobis_min_distance": unseen_dx.get("mahalanobis_min_distance"),
                "threshold": unseen_dx.get("mahalanobis_threshold"),
                "nearest_candidates": [c["failure_mode"] for c in unseen_dx.get("top3_candidates", [])],
            },
        }
        print(
            f"Classifier Calibration | Brier raw={diag_eval['top_class_brier_raw']} -> "
            f"cal={diag_eval['top_class_brier_calibrated']} | unseen={diag_eval['unseen_fault_check']['likely_failure_mode']}"
        )

    if args.save:
        res_dir = ROOT / "results"
        save_json_report(a1_results, res_dir / "metrics_a1_monitoring.json")
        save_json_report(a2_results, res_dir / "metrics_a2_prediction.json")
        save_json_report(loc, res_dir / "fault_localization_accuracy.json")
        if diag_eval:
            save_json_report(diag_eval, res_dir / "metrics_diagnosis_calibration.json")
            _save_reliability_plot(
                diag_eval["reliability_bins"],
                res_dir / "figures" / "classifier_reliability.png",
                brier_raw=diag_eval["top_class_brier_raw"],
                brier_cal=diag_eval["top_class_brier_calibrated"],
                ece=diag_eval["ece"],
            )
        logger.info("Saved evaluation JSON reports and figures to %s", res_dir)


def _save_reliability_plot(
    bins: list[dict],
    out_path: Path,
    *,
    brier_raw: float | None,
    brier_cal: float | None,
    ece: float | None,
) -> None:
    """Render clean classifier reliability diagram PNG using Pillow (zero extra dependencies)."""
    from PIL import Image, ImageDraw

    out_path.parent.mkdir(parents=True, exist_ok=True)
    w, h = 640, 420
    pad_l, pad_r, pad_t, pad_b = 70, 36, 52, 58
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b

    img = Image.new("RGB", (w, h), (10, 22, 40))
    draw = ImageDraw.Draw(img)

    # Grid & axes
    for step in range(6):
        frac = step / 5.0
        x = int(pad_l + frac * pw)
        y = int(pad_t + (1.0 - frac) * ph)
        draw.line([(pad_l, y), (pad_l + pw, y)], fill=(30, 48, 74), width=1)
        draw.line([(x, pad_t), (x, pad_t + ph)], fill=(30, 48, 74), width=1)
        draw.text((x - 10, pad_t + ph + 8), f"{frac:.1f}", fill=(160, 178, 200))
        draw.text((pad_l - 34, y - 6), f"{frac:.1f}", fill=(160, 178, 200))

    draw.rectangle([pad_l, pad_t, pad_l + pw, pad_t + ph], outline=(90, 120, 160), width=2)
    # Perfect calibration diagonal
    draw.line([(pad_l, pad_t + ph), (pad_l + pw, pad_t)], fill=(120, 140, 165), width=2)

    pts: list[tuple[int, int]] = []
    for b in bins:
        mp = b.get("mean_predicted_prob")
        of = b.get("observed_frequency")
        if mp is None or of is None:
            continue
        px = int(pad_l + float(mp) * pw)
        py = int(pad_t + (1.0 - float(of)) * ph)
        pts.append((px, py))

    if len(pts) >= 2:
        draw.line(pts, fill=(34, 229, 168), width=3)
    for px, py in pts:
        draw.ellipse([px - 5, py - 5, px + 5, py + 5], fill=(56, 189, 248), outline=(255, 255, 255))

    title = "9-Fault Classifier Reliability Diagram (Temperature Scaled)"
    sub = f"Brier raw={brier_raw} -> cal={brier_cal} | ECE={ece}"
    draw.text((pad_l, 12), title, fill=(240, 246, 252))
    draw.text((pad_l, 30), sub, fill=(148, 197, 232))
    draw.text((pad_l + pw // 2 - 60, h - 22), "Mean Predicted Probability", fill=(180, 196, 214))
    draw.text((8, pad_t - 16), "Observed", fill=(180, 196, 214))
    img.save(out_path, format="PNG")


if __name__ == "__main__":
    main()
