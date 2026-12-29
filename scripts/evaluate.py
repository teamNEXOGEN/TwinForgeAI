"""Held-out evaluation comparing pipeline outputs against ground truth on unused seeds."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import numpy as np
import pandas as pd

from twinforge import Engine
from twinforge.anomaly import DiagnosisHysteresis, diagnose_fault
from twinforge.decide import (
    ACTION_INSPECT,
    ACTION_REDUCE_LOAD_AND_REPAIR_NOW,
    ACTION_SCHEDULE_REPAIR,
    compare_maintenance_policies,
)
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
from twinforge.profile import health_signals
from twinforge.simulate import generate_pump
from twinforge.simulate.faults import PUMP_FAULT_MODES, degradation_curve
from twinforge.utils import configure_logging
from twinforge.whatif import simulate_counterfactual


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

    state_est = _evaluate_healthy_state_estimation(engine, seeds=(201, 212, 213), hours=args.hours)
    print(
        f"State Estimation (healthy held-out, n={state_est['n_samples']}): "
        f"mean_MAE={state_est['summary']['mean_mae']:.4f}, "
        f"mean_nMAE_limit={state_est['summary']['mean_nmae_limit_pct']:.2f}%"
    )

    whatif_cmp = _evaluate_whatif_vs_simulator(engine)
    print(
        f"What-If vs Simulator ({len(whatif_cmp['cases'])} cases): "
        f"mean_abs_rul_err={whatif_cmp['summary']['mean_abs_rul_error_h']} h"
    )

    policy_50 = _evaluate_policy_50plus(engine, n_episodes=60, start_seed=220)
    print(
        f"Policy Comparison ({policy_50['n_episodes']} episodes): "
        f"predictive_avg_cost={policy_50['policies']['predictive']['avg_cost_per_episode']:.2f} vs "
        f"fixed_interval={policy_50['policies']['fixed_interval']['avg_cost_per_episode']:.2f}"
    )

    if args.save:
        res_dir = ROOT / "results"
        save_json_report(a1_results, res_dir / "metrics_a1_monitoring.json")
        save_json_report(a2_results, res_dir / "metrics_a2_prediction.json")
        save_json_report(loc, res_dir / "fault_localization_accuracy.json")
        save_json_report(state_est, res_dir / "metrics_state_estimation.json")
        save_json_report(whatif_cmp, res_dir / "metrics_whatif_consistency.json")
        save_json_report(policy_50, res_dir / "metrics_policy_50plus.json")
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


def _evaluate_healthy_state_estimation(
    engine: Engine,
    seeds: tuple[int, ...] = (201, 212, 213),
    hours: float = 72.0,
) -> dict[str, object]:
    """Evaluate per-signal state-estimation MAE and normalized errors on unseen healthy held-out runs."""
    frames = []
    for seed in seeds:
        df_h, _ = generate_pump(hours=hours, seed=seed, fault=None)
        frames.append(df_h)
    df_all = pd.concat(frames, ignore_index=True)
    expected = engine.baseline.expected(df_all)

    sig_cfgs = engine.profile["signals"]
    per_signal: dict[str, dict[str, object]] = {}
    maes: list[float] = []
    nmae_limits: list[float] = []
    nmae_sigmas: list[float] = []
    nmae_ranges: list[float] = []
    r2s: list[float] = []

    for sig in health_signals(engine.profile):
        y_true = pd.to_numeric(df_all[sig], errors="coerce").to_numpy(dtype=float)
        y_pred = pd.to_numeric(expected[sig], errors="coerce").to_numpy(dtype=float)
        err = y_true - y_pred
        mae = float(np.mean(np.abs(err)))
        rmse = float(np.sqrt(np.mean(err ** 2)))
        limit_delta = float(sig_cfgs[sig].get("limit_delta", 1.0))
        sigma = max(float(engine.baseline.sigma.get(sig, 1.0)), 1e-6)
        span = max(float(np.max(y_true) - np.min(y_true)), 1e-6)
        ss_res = float(np.sum(err ** 2))
        ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 1e-12 else 0.0

        nmae_limit_pct = 100.0 * mae / limit_delta
        nmae_sigma = mae / sigma
        nmae_range_pct = 100.0 * mae / span

        per_signal[sig] = {
            "unit": str(sig_cfgs[sig]["unit"]),
            "limit_delta": round(limit_delta, 4),
            "residual_sigma": round(sigma, 4),
            "mae": round(mae, 4),
            "rmse": round(rmse, 4),
            "nmae_limit_pct": round(nmae_limit_pct, 3),
            "nmae_sigma": round(nmae_sigma, 4),
            "nmae_range_pct": round(nmae_range_pct, 3),
            "r2": round(r2, 4),
        }
        maes.append(mae)
        nmae_limits.append(nmae_limit_pct)
        nmae_sigmas.append(nmae_sigma)
        nmae_ranges.append(nmae_range_pct)
        r2s.append(r2)

    return {
        "seeds": list(seeds),
        "hours_per_seed": float(hours),
        "n_samples": int(len(df_all)),
        "heldout_only": True,
        "normalization_definitions": {
            "nmae_limit_pct": "100 * MAE / limit_delta (percentage of stated functional deviation limit)",
            "nmae_sigma": "MAE / residual_sigma (multiples of validation residual standard deviation)",
            "nmae_range_pct": "100 * MAE / (max - min) across held-out healthy samples",
        },
        "summary": {
            "mean_mae": round(float(np.mean(maes)), 4),
            "mean_nmae_limit_pct": round(float(np.mean(nmae_limits)), 3),
            "max_nmae_limit_pct": round(float(np.max(nmae_limits)), 3),
            "mean_nmae_sigma": round(float(np.mean(nmae_sigmas)), 4),
            "mean_nmae_range_pct": round(float(np.mean(nmae_ranges)), 3),
            "mean_r2": round(float(np.mean(r2s)), 4),
        },
        "per_signal": per_signal,
    }


def _evaluate_whatif_vs_simulator(
    engine: Engine,
    *,
    seed: int = 202,
    split_h: float = 42.0,
    total_h: float = 120.0,
    onset_h: float = 18.0,
    fail_h: float = 66.0,
) -> dict[str, object]:
    """Compare twin what-if predictions against counterfactual simulator runs with sensitivity bands."""
    df_base, truth_base = generate_pump(
        hours=total_h,
        seed=seed,
        fault="bearing_wear",
        onset_h=onset_h,
        fail_h=fail_h,
        load_mean=0.70,
        load_amp=0.15,
        ambient_mean=28.0,
        ambient_amp=4.0,
        shape="load_driven",
    )
    split_step = int(round(split_h * 60))

    engine.reset()
    for i in range(0, split_step, 30):
        engine.ingest(df_base.iloc[i : i + 30].to_dict("records"))

    snap = engine.state.snapshot()
    fc = engine.forecast("bearing")
    rate = float(fc.get("rate_per_h") or 0.0)

    # Reconstruct exact simulator trajectory for t < split_h, then apply counterfactual levers for t >= split_h.
    t_arr = np.arange(len(df_base), dtype=float) / 60.0
    load_base = df_base["load"].to_numpy(dtype=float)
    amb_base = df_base["ambient_temp"].to_numpy(dtype=float)
    # Match generator's load_driven damage up to split_step cleanly from truth_base
    dmg_prefix = truth_base["damage"].to_numpy(dtype=float)[:split_step]
    dt = np.diff(t_arr, prepend=t_arr[0])
    base_rate = 1.0 / (fail_h - onset_h)

    specs: list[dict[str, object]] = [
        {
            "case": "baseline",
            "label": "Baseline (no change)",
            "load_delta_pct": 0.0,
            "ambient_delta_c": 0.0,
            "repair_at_h": None,
            "extra_damage_pct": 0.0,
        },
        {
            "case": "load_plus_30pct",
            "label": "Load +30%",
            "load_delta_pct": 30.0,
            "ambient_delta_c": 0.0,
            "repair_at_h": None,
            "extra_damage_pct": 0.0,
        },
        {
            "case": "ambient_plus_8c",
            "label": "Ambient +8 °C",
            "load_delta_pct": 0.0,
            "ambient_delta_c": 8.0,
            "repair_at_h": None,
            "extra_damage_pct": 0.0,
        },
        {
            "case": "delayed_repair",
            "label": "Delayed repair (@ +30 h)",
            "load_delta_pct": 0.0,
            "ambient_delta_c": 0.0,
            "repair_at_h": 30.0,
            "extra_damage_pct": 0.0,
        },
        {
            "case": "extra_damage",
            "label": "Extra damage (+20%)",
            "load_delta_pct": 0.0,
            "ambient_delta_c": 0.0,
            "repair_at_h": None,
            "extra_damage_pct": 20.0,
        },
    ]

    cases_out: list[dict[str, object]] = []
    abs_errors: list[float] = []

    for sp in specs:
        lf = 1.0 + float(sp["load_delta_pct"]) / 100.0
        ad = float(sp["ambient_delta_c"])
        rep_rel = sp["repair_at_h"]
        ed = float(sp["extra_damage_pct"]) / 100.0

        # 1. Twin prediction (RUL + 48h trajectory + sensitivity over exponents)
        sim_twin = simulate_counterfactual(
            snap,
            component="bearing",
            rate_per_h=rate,
            baseline=engine.baseline,
            profile=engine.profile,
            load_delta_pct=float(sp["load_delta_pct"]),
            ambient_delta_c=ad,
            extra_damage_pct=float(sp["extra_damage_pct"]),
            repair_at_h=float(rep_rel) if rep_rel is not None else None,
            rul_h=fc.get("rul_h"),
            rul_low_h=fc.get("rul_low_h"),
            rul_high_h=fc.get("rul_high_h"),
            risk0=fc.get("risk_in_horizon"),
            hours=48,
        )
        sens = sim_twin["sensitivity_band"]

        # 2. Counterfactual simulator trajectory for t >= split_h under the same perturbation
        load_cf = load_base.copy()
        amb_cf = amb_base.copy()
        load_cf[split_step:] = np.clip(load_cf[split_step:] * lf, 0.2, 1.45)
        amb_cf[split_step:] = amb_cf[split_step:] + ad
        accel_cf = (load_cf[split_step:] / 0.7) ** 3.0 * np.maximum(0.1, 1.0 + 0.02 * (amb_cf[split_step:] - 28.0))
        inc_post = base_rate * accel_cf * dt[split_step:]
        start_dmg = min(1.2, float(dmg_prefix[-1]) + ed)
        dmg_post = np.clip(start_dmg + np.cumsum(inc_post), 0.0, 1.2)
        if rep_rel is not None:
            rep_abs_h = split_h + float(rep_rel)
            t_post = t_arr[split_step:]
            dmg_post = np.where(t_post >= rep_abs_h, 0.05, dmg_post)

        cross = np.flatnonzero(dmg_post >= 1.0)
        sim_rul_h = round(float(cross[0] / 60.0), 2) if len(cross) > 0 else None
        sim_fail_h = round(float(split_h + sim_rul_h), 2) if sim_rul_h is not None else None

        twin_rul = sim_twin["result"].get("rul_hours")
        twin_fail_h = round(float(split_h + float(twin_rul)), 2) if twin_rul is not None else None
        abs_err = round(abs(float(twin_rul) - float(sim_rul_h)), 2) if (twin_rul is not None and sim_rul_h is not None) else None
        if abs_err is not None:
            abs_errors.append(abs_err)

        cases_out.append(
            {
                "case": sp["case"],
                "label": sp["label"],
                "levers": {
                    "load_delta_pct": sp["load_delta_pct"],
                    "ambient_delta_c": ad,
                    "repair_at_h": rep_rel,
                    "extra_damage_pct": sp["extra_damage_pct"],
                },
                "twin_rul_h": twin_rul,
                "twin_fail_h": twin_fail_h,
                "twin_hours_to_limit": sim_twin["hours_to_limit"],
                "twin_risk": sim_twin["result"]["risk"],
                "simulator_rul_h": sim_rul_h,
                "simulator_fail_h": sim_fail_h,
                "abs_rul_error_h": abs_err,
                "abs_fail_time_error_h": abs_err,
                "sensitivity_band": {
                    "load_exponents": sens["load_exponents"],
                    "ambient_rates_per_degC": sens["ambient_rates_per_degC"],
                    "rul_hours": sens["rul_hours"],
                    "hours_to_limit": sens["hours_to_limit"],
                    "risk": sens["risk"],
                },
            }
        )

    return {
        "anchor": {
            "seed": seed,
            "component": "bearing",
            "fault": "bearing_wear",
            "split_h": split_h,
            "current_index": round(float(snap["components"]["bearing"]["index"]), 4),
            "twin_baseline_rul_h": round(float(fc["rul_h"]), 2) if fc.get("rul_h") is not None else None,
            "twin_rate_per_h": round(rate, 5),
        },
        "disclosure": (
            "Both the what-if twin model and the synthetic simulator use the same assumed degradation laws "
            "(wear rate proportional to load_factor^3.0 and +2% per +1 degC ambient rise); therefore, "
            "agreement between twin predictions and simulator failure times demonstrates internal mathematical "
            "consistency under those assumed laws, NOT empirical real-world validity."
        ),
        "cases": cases_out,
        "summary": {
            "mean_abs_rul_error_h": round(float(np.mean(abs_errors)), 2) if abs_errors else None,
            "max_abs_rul_error_h": round(float(np.max(abs_errors)), 2) if abs_errors else None,
            "n_comparable_cases": len(abs_errors),
        },
    }


def _evaluate_policy_50plus(
    engine: Engine,
    *,
    n_episodes: int = 60,
    start_seed: int = 220,
    horizon_h: float = 72.0,
) -> dict[str, object]:
    """Compare predictive vs fixed-interval & run-to-failure across >=50 episodes with 95% CIs and false-alarm costs."""
    episodes: list[dict[str, object]] = []
    maint_cfg = engine.profile["maintenance"]
    faults = list(PUMP_FAULT_MODES)

    for idx in range(n_episodes):
        seed = start_seed + idx
        # 25% healthy episodes (15/60) to test false-alarm & unnecessary-repair costs; 75% across all 9 pump faults
        is_healthy = (idx % 4 == 0)
        if is_healthy:
            fault = None
            onset_h = 0.0
            fail_h = horizon_h
            shape = "power"
        else:
            fault = faults[(idx - idx // 4 - 1) % len(faults)]
            onset_h = float(12 + (idx % 5) * 2)  # 12..20 h
            # Span both faster faults (<36h) and slower faults (44..66h) so fixed-interval tradeoffs show honestly
            fail_h = float(32 + (idx % 7) * 5)  # 32..62 h
            shape = "load_driven" if fault == "bearing_wear" else "power"

        df, truth = generate_pump(
            hours=horizon_h,
            seed=seed,
            fault=fault,
            onset_h=onset_h,
            fail_h=fail_h,
            shape=shape,
        )
        dmg = truth["damage"].to_numpy(dtype=float)
        fail_steps = np.flatnonzero(dmg >= 1.0)
        true_fail_h = (float(fail_steps[0]) / 60.0) if (fault is not None and len(fail_steps) > 0) else None

        engine.reset()
        pred_repair_at_h: float | None = None
        false_alarm_count = 0
        # Causal hourly evaluation (60 samples = 1 hour per step)
        for hour_idx in range(int(horizon_h)):
            sl = df.iloc[hour_idx * 60 : (hour_idx + 1) * 60]
            if sl.empty:
                break
            snap = engine.ingest(sl.to_dict("records"))
            worst_comp = max(
                snap["components"].items(),
                key=lambda kv: kv[1].get("index", 0.0),
            )[0]
            rec = engine.advise(worst_comp)
            action = rec["action"]

            # Count false-alarm inspections on healthy runs or prior to true fault onset
            if is_healthy or (hour_idx + 1) < onset_h:
                if action == ACTION_INSPECT or any(c.get("alert") for c in snap["components"].values()):
                    false_alarm_count += 1

            if pred_repair_at_h is None and hour_idx >= 6 and action in (
                ACTION_SCHEDULE_REPAIR,
                ACTION_REDUCE_LOAD_AND_REPAIR_NOW,
            ):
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
                "false_alarm_count": false_alarm_count,
            }
        )

    cmp = compare_maintenance_policies(
        episodes,
        maint_cfg,
        fixed_interval_h=36,
        n_bootstrap=1000,
        bootstrap_seed=42,
    )
    return {
        "n_episodes": len(episodes),
        "seed_range": [start_seed, start_seed + n_episodes - 1],
        "fixed_interval_h": 36,
        "horizon_h": float(horizon_h),
        "bootstrap_resamples": 1000,
        "includes_false_alarm_costs": True,
        **cmp,
    }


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
