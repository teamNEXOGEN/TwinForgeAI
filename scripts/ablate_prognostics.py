"""Ablation study of state-space Kalman ensemble, asymmetric loss/bias correction,
P20 decision RUL, and per-component conformal risk calibration on held-out seeds.

Writes results/ablation_prognostics.json and results/ablation_prognostics.md.
Strictly avoids leakage: fits on training seeds (30..121), calibrates on validation
seeds (130..174), and evaluates exclusively on unseen held-out test seeds (202..237).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import numpy as np

from twinforge import Engine
from twinforge.anomaly.classifier import FAULT_TO_COMPONENT
from twinforge.decide import evaluate_action_rules, optimize_maintenance_timing
from twinforge.evaluate import (
    alpha_lambda_accuracy,
    brier_score,
    evaluate_rul,
    expected_calibration_error,
    prognostic_horizon,
    relative_accuracy,
    rul_coverage,
    rul_signed_error,
    save_json_report,
)
from twinforge.predict import KalmanDegradationFilter, RULForecaster, degradation_index
from twinforge.predict.forecaster import extract_rul_features
from twinforge.preprocess import validate
from twinforge.profile import load_profile
from twinforge.simulate import PUMP_FAULT_MODES, generate_pump
from twinforge.state import Baseline
from twinforge.utils import set_global_seed


def _build_dataset(
    baseline: Baseline,
    profile: dict[str, Any],
    specs: list[tuple[int, str, float, float, str]],
) -> tuple[np.ndarray, np.ndarray]:
    X_list: list[np.ndarray] = []
    y_list: list[float] = []
    min_idx = float(profile["predict"]["min_index"])
    sp_s = float(profile["sample_seconds"])
    kf_filter = KalmanDegradationFilter()

    for seed, mode, hours, fail_h, shape in specs:
        onset_h = max(4.0, min(hours * 0.30, fail_h * 0.35))
        df, truth = generate_pump(
            hours=hours,
            seed=seed,
            fault=mode,
            onset_h=onset_h,
            fail_h=fail_h,
            shape=shape,
        )
        clean, _ = validate(df, profile)
        resid = baseline.residuals(clean)
        idx_df = degradation_index(resid, profile)
        comp = FAULT_TO_COMPONENT[mode]
        series = idx_df[comp].to_numpy(dtype=float)

        fail_idx = (
            int(np.argmax(truth["failed"].to_numpy()))
            if truth["failed"].any()
            else int(fail_h * 60)
        )
        true_fail_h = fail_idx / 60.0
        kf_series = kf_filter.filter_series(series, sample_seconds=sp_s)

        for pos in range(120, min(len(df), fail_idx), 20):
            prefix = series[: pos + 1]
            valid = prefix[~np.isnan(prefix)]
            if len(valid) < 60 or float(valid[-1]) < min_idx:
                continue
            rem_h = max(0.0, true_fail_h - (pos / 60.0))
            tail_kf = {
                "level": float(kf_series["level"][pos]),
                "rate_per_h": float(kf_series["rate_per_h"][pos]),
                "level_std": float(kf_series["level_std"][pos]),
                "rate_std_per_h": float(kf_series["rate_std_per_h"][pos]),
                "kf_rul_est": float(kf_series["kf_rul_est"][pos]),
            }
            X_list.append(
                extract_rul_features(
                    valid[-1500:], sample_seconds=sp_s, component=comp, kf_state=tail_kf
                )
            )
            y_list.append(rem_h)

    return np.vstack(X_list), np.asarray(y_list, dtype=float)


def _eval_predictor(
    name: str,
    episodes: list[tuple[int, str, str, Any, np.ndarray, float]],
    profile: dict[str, Any],
    predict_fn: Any,
    decision_quantile: str = "p50",
) -> dict[str, Any]:
    min_idx = float(profile["predict"]["min_index"])
    sp_s = float(profile["sample_seconds"])
    lead_time_h = float(profile["maintenance"]["lead_time_h"])
    all_pred, all_true, all_lo, all_hi = [], [], [], []
    all_risk, all_out = [], []
    ph_list, al_list, cra_list = [], [], []
    bearing_pred, bearing_true = [], []
    comp_probs: dict[str, tuple[list[float], list[int]]] = {}
    decision_lead_margins: list[float] = []
    decision_unsafe_late = 0

    for seed, mode, comp, idx_df, fail_arr, fail_h in episodes:
        series = idx_df[comp].to_numpy(dtype=float)
        ep_pred, ep_true = [], []
        first_action_h: float | None = None

        for pos in range(180, len(series), 60):
            now_h = pos / 60.0
            if now_h >= fail_h:
                break
            prefix = series[: pos + 1]
            valid = prefix[~np.isnan(prefix)]
            if len(valid) < 60 or float(valid[-1]) < min_idx:
                continue
            out = predict_fn(valid[-1500:], sp_s, comp)
            if out.get("rul_h") is None:
                continue

            rem_h = max(0.0, fail_h - now_h)
            pred_h = float(out["rul_h"])
            lo_h = float(out["rul_low_h"])
            hi_h = float(out["rul_high_h"])
            risk = out.get("risk_in_horizon")
            outcome = 1 if rem_h <= 24.0 else 0

            ep_pred.append(pred_h)
            ep_true.append(rem_h)
            all_pred.append(pred_h)
            all_true.append(rem_h)
            all_lo.append(lo_h)
            all_hi.append(hi_h)
            if mode == "bearing_wear":
                bearing_pred.append(pred_h)
                bearing_true.append(rem_h)
            if risk is not None:
                r_f = float(risk)
                all_risk.append(r_f)
                all_out.append(outcome)
                bucket = comp_probs.setdefault(comp, ([], []))
                bucket[0].append(r_f)
                bucket[1].append(outcome)

            # Evaluate decision action using selected decision RUL quantile (p20 vs p50)
            dec_rul = (
                float(out["rul_p20_h"])
                if (decision_quantile == "p20" and out.get("rul_p20_h") is not None)
                else pred_h
            )
            fc_dec = {
                "status": "degrading",
                "rul_h": pred_h,
                "rul_p20_h": dec_rul,
                "rul_low_h": dec_rul if decision_quantile == "p20" else lo_h,
                "rul_high_h": hi_h,
                "risk_in_horizon": risk,
            }
            comp_state = {"index": float(valid[-1]), "alert": True, "data_quality": "ok"}
            action = evaluate_action_rules(comp_state, fc_dec, profile["maintenance"])
            if action == "REDUCE_LOAD_AND_REPAIR_NOW" and first_action_h is None:
                first_action_h = now_h

        if ep_pred:
            ph = prognostic_horizon(ep_pred, ep_true, alpha=0.15)
            al = alpha_lambda_accuracy(ep_pred, ep_true, alpha=0.25)
            cra = relative_accuracy(ep_pred, ep_true)
            if ph["prognostic_horizon_h"] is not None:
                ph_list.append(float(ph["prognostic_horizon_h"]))
            if al["alpha_lambda_accuracy"] is not None:
                al_list.append(float(al["alpha_lambda_accuracy"]))
            if cra is not None:
                cra_list.append(float(cra))

        actual_lead = (fail_h - first_action_h) if first_action_h is not None else 0.0
        decision_lead_margins.append(actual_lead - lead_time_h)
        if actual_lead < lead_time_h - 1.0:
            decision_unsafe_late += 1

    signed = rul_signed_error(all_pred, all_true)
    bearing_signed = rul_signed_error(bearing_pred, bearing_true)
    cov = rul_coverage(all_lo, all_hi, all_true)
    ece_overall = expected_calibration_error(all_risk, all_out, n_bins=10) if all_risk else None
    comp_eces = {
        c: round(expected_calibration_error(ps, ys, n_bins=5), 4)
        for c, (ps, ys) in sorted(comp_probs.items())
        if len(ps) >= 5
    }
    mean_comp_ece = float(np.mean(list(comp_eces.values()))) if comp_eces else None

    return {
        "stage": name,
        "decision_quantile": decision_quantile,
        "mae_h": round(float(signed["mae"]), 4),
        "mean_signed_error_h": round(float(signed["mean_signed_error"]), 4),
        "late_warning_fraction": round(float(signed["late_warning_fraction"]), 4),
        "bearing_wear_signed_h": round(float(bearing_signed["mean_signed_error"]), 4)
        if bearing_signed["mean_signed_error"] is not None
        else None,
        "bearing_wear_late_frac": round(float(bearing_signed["late_warning_fraction"]), 4)
        if bearing_signed["late_warning_fraction"] is not None
        else None,
        "prognostic_horizon_h": round(float(np.mean(ph_list)), 4) if ph_list else None,
        "alpha_lambda_accuracy": round(float(np.mean(al_list)), 4) if al_list else None,
        "relative_accuracy": round(float(np.mean(cra_list)), 4) if cra_list else None,
        "coverage_90": round(float(cov), 4) if cov is not None else None,
        "ece": round(float(ece_overall), 4) if ece_overall is not None else None,
        "mean_component_ece": round(mean_comp_ece, 4) if mean_comp_ece is not None else None,
        "brier_score": round(float(brier_score(all_risk, all_out)), 4) if all_risk else None,
        "mean_decision_margin_h": round(float(np.mean(decision_lead_margins)), 4),
        "late_decision_episodes": int(decision_unsafe_late),
        "total_episodes": len(episodes),
        "n_predictions": len(all_pred),
        "per_component_ece": comp_eces,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run prognostic ensemble & calibration ablation.")
    parser.add_argument("--seeds-per-fault", type=int, default=4)
    parser.add_argument("--hours", type=float, default=72.0)
    args = parser.parse_args()

    set_global_seed(100)
    profile = load_profile()
    baseline = Baseline.load(ROOT / "models")

    # Training & validation splits strictly disjoint from held-out seeds 201..260
    train_specs: list[tuple[int, str, float, float, str]] = []
    shapes = ("power", "linear", "load_driven", "power", "linear", "load_driven", "power", "power", "load_driven", "step")
    durations = ((48.0, 44.0), (72.0, 66.0), (60.0, 54.0), (36.0, 32.0), (80.0, 72.0), (54.0, 48.0), (72.0, 66.0), (68.0, 62.0), (72.0, 64.0), (48.0, 42.0))
    sc = 30
    for mode in PUMP_FAULT_MODES:
        for k in range(10):
            hrs, fh = durations[k % len(durations)]
            train_specs.append((sc, mode, hrs, fh, shapes[k % len(shapes)]))
            sc += 1
    train_specs.append((191, "bearing_wear", 12.0, 10.0, "linear"))
    train_specs.append((192, "cavitation", 12.0, 10.0, "linear"))

    val_specs: list[tuple[int, str, float, float, str]] = []
    vc = 130
    val_durations = ((72.0, 66.0), (54.0, 48.0), (60.0, 54.0), (48.0, 42.0), (68.0, 62.0))
    val_shapes = ("power", "power", "power", "power", "load_driven")
    for mode in PUMP_FAULT_MODES:
        for rep in range(5):
            hrs, fh = val_durations[rep]
            val_specs.append((vc, mode, hrs, fh, val_shapes[rep]))
            vc += 1

    print("Building training and validation datasets...")
    X_tr, y_tr = _build_dataset(baseline, profile, train_specs)
    X_val, y_val = _build_dataset(baseline, profile, val_specs)

    # Non-Kalman 22-column feature matrix for Stage 0 baseline isolation
    X_tr_no_kf = np.column_stack([X_tr[:, :21], X_tr[:, -1:]])
    X_val_no_kf = np.column_stack([X_val[:, :21], X_val[:, -1:]])

    print("Generating held-out test episodes (seeds 202..237)...")
    episodes: list[tuple[int, str, str, Any, np.ndarray, float]] = []
    seed_cursor = 202
    for rep in range(args.seeds_per_fault):
        for mode in PUMP_FAULT_MODES:
            comp = FAULT_TO_COMPONENT[mode]
            df, truth = generate_pump(
                hours=args.hours,
                seed=seed_cursor,
                fault=mode,
                onset_h=24.0,
                fail_h=66.0,
            )
            seed_cursor += 1
            clean, _ = validate(df, profile)
            resid = baseline.residuals(clean)
            idx_df = degradation_index(resid, profile)
            fail_arr = truth["failed"].to_numpy()
            fail_idx = int(np.argmax(fail_arr)) if fail_arr.any() else int(66.0 * 60)
            episodes.append((seed_cursor - 1, mode, comp, idx_df, fail_arr, fail_idx / 60.0))

    # Stage 0: Baseline GBDT CQR (22 non-Kalman features, p50, global isotonic risk)
    m_base = RULForecaster(
        confidence=0.92,
        horizon_h=24.0,
        random_state=42,
        point_quantile=0.50,
        use_kalman_ensemble=False,
        use_bias_correction=False,
        use_conformal_risk=False,
    ).fit(X_tr_no_kf, y_tr, X_val=X_val_no_kf, y_rul_val=y_val)

    def _predict_base(arr: np.ndarray, ss: float, comp_name: str) -> dict[str, Any]:
        if len(arr) < 60 or float(arr[-1]) < float(profile["predict"]["min_index"]):
            return {"rul_h": None}
        f_full = extract_rul_features(arr, ss, comp_name)
        f_22 = np.concatenate([f_full[:21], f_full[-1:]]).reshape(1, -1)
        q_med = float(max(0.0, m_base.model_med.predict(f_22)[0]))
        q_lo = float(max(0.0, min(q_med, m_base.model_low.predict(f_22)[0])))
        q_hi = float(max(q_med, m_base.model_high.predict(f_22)[0]))
        sc_den = max(q_hi - q_lo, 0.15 * q_med, 2.5)
        from twinforge.predict.forecaster import PUMP_COMPONENT_INDEX
        cid = PUMP_COMPONENT_INDEX.get(comp_name, -1)
        pad = float(m_base.cqr_scale_by_comp.get(cid, m_base.cqr_scale)) * sc_den
        raw_r = float(m_base._raw_horizon_prob(np.array([q_med]), np.array([q_lo]), np.array([q_hi]))[0])
        risk = float(np.clip(m_base.risk_calibrator.calibrate(raw_r), 0.0, 1.0))
        return {
            "rul_h": q_med,
            "rul_p20_h": q_med,
            "rul_low_h": max(0.0, q_lo - pad),
            "rul_high_h": max(q_med, q_hi + pad),
            "risk_in_horizon": risk,
        }

    # Stage 1: Kalman State-Space Filter alone
    kf_only = KalmanDegradationFilter()

    # Stage 2: + Ensemble (GBDT p50 + Kalman State-Space, no bias correction)
    m_ens = RULForecaster(
        confidence=0.92,
        horizon_h=24.0,
        random_state=42,
        point_quantile=0.50,
        use_kalman_ensemble=True,
        use_bias_correction=False,
        use_conformal_risk=False,
    ).fit(X_tr, y_tr, X_val=X_val, y_rul_val=y_val)

    # Stage 3: + Asymmetric Loss (tau=0.38) + Validation Bias Correction
    m_asym = RULForecaster(
        confidence=0.92,
        horizon_h=24.0,
        random_state=42,
        point_quantile=0.38,
        use_kalman_ensemble=True,
        use_bias_correction=True,
        use_conformal_risk=False,
    ).fit(X_tr, y_tr, X_val=X_val, y_rul_val=y_val)

    # Stage 5: Full Model (+ P20 decision RUL + Per-Component Conformal Risk Calibration)
    m_full = RULForecaster.load(ROOT / "models")
    if m_full is None:
        m_full = RULForecaster(
            confidence=0.92,
            horizon_h=24.0,
            random_state=42,
            point_quantile=0.38,
            use_kalman_ensemble=True,
            use_bias_correction=True,
            use_conformal_risk=True,
        ).fit(X_tr, y_tr, X_val=X_val, y_rul_val=y_val)

    rows = [
        _eval_predictor("0_baseline_gbdt_p50_isotonic", episodes, profile, _predict_base, decision_quantile="p50"),
        _eval_predictor("1_kalman_state_space_only", episodes, profile, lambda arr, ss, c: kf_only.predict_rul(arr, ss, horizon_h=24.0), decision_quantile="p50"),
        _eval_predictor("2_ensemble_gbdt_plus_kalman", episodes, profile, lambda arr, ss, c: m_ens.predict(arr, ss, c), decision_quantile="p50"),
        _eval_predictor("3_plus_asymmetric_loss_bias", episodes, profile, lambda arr, ss, c: m_asym.predict(arr, ss, c), decision_quantile="p50"),
        _eval_predictor("4_plus_p20_decision_rul", episodes, profile, lambda arr, ss, c: m_asym.predict(arr, ss, c), decision_quantile="p20"),
        _eval_predictor("5_plus_conformal_risk_cal", episodes, profile, lambda arr, ss, c: m_full.predict(arr, ss, c), decision_quantile="p20"),
    ]

    summary = {
        "heldout_episodes": len(episodes),
        "seeds_per_fault": args.seeds_per_fault,
        "ablation": rows,
        "ensemble_gain_mae_h": round(rows[0]["mae_h"] - rows[2]["mae_h"], 4),
        "full_late_warning_fraction": rows[-1]["late_warning_fraction"],
        "full_bearing_wear_late_frac": rows[-1]["bearing_wear_late_frac"],
        "full_heldout_ece": rows[-1]["ece"],
    }
    save_json_report(summary, ROOT / "results" / "ablation_prognostics.json")

    lines = [
        "# Prognostics Ensemble & Conformal Calibration Ablation (Held-Out Seeds)",
        "",
        f"Evaluated on {len(episodes)} unseen held-out test episodes ({args.seeds_per_fault} seeds x 9 pump faults; zero training/calibration leakage).",
        "",
        "| Stage | MAE (h) | Signed Err (h) | Late Frac | Bearing Late Frac | PH (h) | Alpha-Lambda | Rel Acc | Cov 90% | ECE | Comp ECE | Brier | Late Decisions |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in rows:
        lines.append(
            f"| `{r['stage']}` | {r['mae_h']:.2f} | {r['mean_signed_error_h']:+.2f} | "
            f"{r['late_warning_fraction']:.3f} | {r['bearing_wear_late_frac']:.3f} | "
            f"{r['prognostic_horizon_h']:.2f} | {r['alpha_lambda_accuracy']:.3f} | "
            f"{r['relative_accuracy']:.3f} | {r['coverage_90']:.3f} | "
            f"{r['ece']:.4f} | {r['mean_component_ece']:.4f} | {r['brier_score']:.4f} | "
            f"{r['late_decision_episodes']}/{r['total_episodes']} |"
        )
    md = "\n".join(lines) + "\n"
    (ROOT / "results" / "ablation_prognostics.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
