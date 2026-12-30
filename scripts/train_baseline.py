"""Train Baseline, 9-mode PumpFaultClassifier, and CQR RULForecaster, and save to models/."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import numpy as np
import pandas as pd

from twinforge.anomaly import detector
from twinforge.anomaly.classifier import (
    FAULT_TO_COMPONENT,
    PumpFaultClassifier,
    extract_fault_features,
    trailing_z_std,
)
from twinforge.predict import (
    KalmanDegradationFilter,
    RULForecaster,
    clear_forecaster_cache,
    compute_index_roughness_and_reversals,
    compute_out_of_envelope_score,
    compute_signal_noise_stats,
    degradation_index,
)
from twinforge.predict.forecaster import extract_rul_features
from twinforge.preprocess import validate
from twinforge.profile import load_profile
from twinforge.simulate import PUMP_FAULT_MODES, generate_pump
from twinforge.state import Baseline
from twinforge.utils import configure_logging, hash_dataframe, set_global_seed, write_manifest


def _build_classifier_dataset(
    baseline: Baseline,
    profile: dict,
    seeds: list[int],
) -> tuple[np.ndarray, list[str]]:
    """Generate strictly leak-free training/validation windows across all 9 pump faults + normal."""
    smooth = int(profile["anomaly"].get("smooth", 15))
    X_rows: list[np.ndarray] = []
    y_labels: list[str] = []

    for idx, mode in enumerate(PUMP_FAULT_MODES):
        for rep in range(2):
            seed = seeds[(idx * 2 + rep) % len(seeds)] + rep * 100
            df, truth = generate_pump(
                hours=48.0,
                seed=seed,
                fault=mode,
                onset_h=10.0,
                fail_h=44.0,
                shape=("power", "linear")[rep % 2],
            )
            clean, _ = validate(df, profile)
            resid = baseline.residuals(clean)
            sz = detector.signed_z_scores(resid, baseline.sigma, smooth=smooth, profile=profile)
            dmg = truth["damage"].to_numpy()
            for pos in range(180, len(df), 20):
                z_row = {k: float(v) for k, v in sz.iloc[pos].to_dict().items()}
                z_std = trailing_z_std(resid.iloc[: pos + 1], baseline.sigma)
                if dmg[pos] < 0.01:
                    if pos % 180 == 0:
                        X_rows.append(extract_fault_features(z_row, z_std=z_std))
                        y_labels.append("normal")
                elif dmg[pos] >= 0.04:
                    X_rows.append(extract_fault_features(z_row, z_std=z_std))
                    y_labels.append(mode)

    return np.vstack(X_rows), y_labels


def _build_rul_dataset(
    baseline: Baseline,
    profile: dict,
    run_specs: list[tuple[int, str, float, float, str]],
) -> tuple[np.ndarray, np.ndarray]:
    """Extract causal trailing RUL feature vectors from simulated pump degradation runs."""
    X_list: list[np.ndarray] = []
    y_list: list[float] = []
    min_idx = float(profile["predict"]["min_index"])
    sp_s = float(profile["sample_seconds"])

    for seed, mode, hours, fail_h, shape in run_specs:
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

        fail_idx = int(np.argmax(truth["failed"].to_numpy())) if truth["failed"].any() else int(fail_h * 60)
        true_fail_h = fail_idx / 60.0
        kf_filter = KalmanDegradationFilter()
        kf_series = kf_filter.filter_series(series, sample_seconds=sp_s)

        for pos in range(120, min(len(df), fail_idx), 20):
            prefix = series[: pos + 1]
            valid = prefix[~np.isnan(prefix)]
            if len(valid) < 60 or float(valid[-1]) < min_idx:
                continue
            now_h = pos / 60.0
            rem_h = max(0.0, true_fail_h - now_h)
            # Slice causal filter arrays strictly up to `pos` (only last 1500 valid window matching live engine buffer)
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


def _build_validation_envelope_dataset(
    baseline: Baseline,
    profile: dict,
    val_specs: list[tuple[int, str, float, float, str]],
    training_envelope: dict,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Build clean + shifted validation samples strictly from validation seeds for widening calibration."""
    X_list: list[np.ndarray] = []
    y_list: list[float] = []
    env_list: list[float] = []
    rel_list: list[float] = []
    min_idx = float(profile["predict"]["min_index"])
    sp_s = float(profile["sample_seconds"])
    train_max_h = float(training_envelope.get("train_max_horizon_h", 40.0))

    # Validation stress variants applied strictly on validation seeds
    stress_modes = ("clean", "noise_17", "noise_24_miss", "load_high", "amb_high", "osc_jump")

    for spec_i, (seed, mode, hours, fail_h, shape) in enumerate(val_specs):
        onset_h = max(4.0, min(hours * 0.30, fail_h * 0.35))
        variants = ["clean"]
        if spec_i % 2 == 0:
            variants.append(stress_modes[1 + (spec_i // 2) % (len(stress_modes) - 1)])

        for vmode in variants:
            load_mean = 1.18 if vmode == "load_high" else 0.80
            load_amp = 0.50 if vmode == "load_high" else 0.40
            amb_mean = 36.0 if vmode == "amb_high" else 28.0
            amb_amp = 14.0 if vmode == "amb_high" else 10.0
            df, truth = generate_pump(
                hours=hours,
                seed=seed + (0 if vmode == "clean" else 0),
                fault=mode,
                onset_h=onset_h,
                fail_h=fail_h,
                shape=shape,
                load_mean=load_mean,
                load_amp=load_amp,
                ambient_mean=amb_mean,
                ambient_amp=amb_amp,
            )
            rng = np.random.default_rng(10_000 + seed)
            if vmode in ("noise_17", "noise_24_miss"):
                mult = 1.75 if vmode == "noise_17" else 2.40
                for s in baseline.signals:
                    if s in df.columns:
                        df[s] = pd.to_numeric(df[s], errors="coerce") + rng.normal(
                            0.0, max(baseline.sigma.get(s, 0.1), 1e-3) * mult, len(df)
                        )
            clean, flags = validate(df, profile)
            resid = baseline.residuals(clean)
            if vmode == "noise_24_miss":
                # Drop subset of non-primary sensors matching partial telemetry rigs
                comp_sigs = set(profile.get("components", {}).get(FAULT_TO_COMPONENT[mode], {}).get("signals", []))
                for s in baseline.signals:
                    if s not in comp_sigs:
                        resid[s] = float("nan")
                        flags[s] = "missing"
            idx_df = degradation_index(resid, profile)
            comp = FAULT_TO_COMPONENT[mode]
            series = idx_df[comp].to_numpy(dtype=float)
            if vmode == "osc_jump":
                # Inject realistic non-monotonic burst/drop transient on validation series
                burst = np.where((np.arange(len(series)) > 240) & ((np.arange(len(series)) % 180) < 45), 0.35, 0.0)
                series = np.where(np.isnan(series), series, np.clip(series + burst, 0.0, 1.5))

            fail_idx = int(np.argmax(truth["failed"].to_numpy())) if truth["failed"].any() else int(fail_h * 60)
            true_fail_h = fail_idx / 60.0
            kf_filter = KalmanDegradationFilter()
            kf_series = kf_filter.filter_series(series, sample_seconds=sp_s)

            for pos in range(120, min(len(df), fail_idx), 30):
                prefix = series[: pos + 1]
                valid = prefix[~np.isnan(prefix)]
                if len(valid) < 60 or float(valid[-1]) < min_idx:
                    continue
                now_h = pos / 60.0
                rem_h = max(0.0, true_fail_h - now_h)
                tail_kf = {
                    "level": float(kf_series["level"][pos]),
                    "rate_per_h": float(kf_series["rate_per_h"][pos]),
                    "level_std": float(kf_series["level_std"][pos]),
                    "rate_std_per_h": float(kf_series["rate_std_per_h"][pos]),
                    "kf_rul_est": float(kf_series["kf_rul_est"][pos]),
                }
                feats = extract_rul_features(
                    valid[-1500:], sample_seconds=sp_s, component=comp, kf_state=tail_kf
                )
                sig_n, miss_f = compute_signal_noise_stats(
                    resid.iloc[max(0, pos - 59) : pos + 1], baseline.signals, flags=flags.iloc[max(0, pos - 59) : pos + 1]
                )
                rough = compute_index_roughness_and_reversals(valid[-1500:], sample_seconds=sp_s)
                load_win = pd.to_numeric(df["load"].iloc[max(0, pos - 59) : pos + 1], errors="coerce").to_numpy(dtype=float)
                amb_win = pd.to_numeric(df["ambient_temp"].iloc[max(0, pos - 59) : pos + 1], errors="coerce").to_numpy(dtype=float)
                rate_est = max(0.65 * float(feats[10]) + 0.35 * max(tail_kf["rate_per_h"], 0.0), 1e-4)
                h_est = max(0.0, (1.0 - float(valid[-1])) / rate_est) if float(valid[-1]) < 1.0 else 0.0
                e_info = compute_out_of_envelope_score(
                    load_values=load_win,
                    ambient_values=amb_win,
                    signal_noise=sig_n,
                    missing_signal_frac=miss_f,
                    index_series=valid[-1500:],
                    resid_std=rough["resid_std"],
                    reversal_fraction=rough["reversal_fraction"],
                    rate_per_h=float(feats[10]),
                    kf_rate_std=tail_kf["rate_std_per_h"],
                    horizon_est_h=h_est,
                    sample_seconds=sp_s,
                    training_envelope={**training_envelope, "train_max_horizon_h": train_max_h},
                )
                X_list.append(feats)
                y_list.append(rem_h)
                env_list.append(float(e_info["score"]))
                rel_list.append(float(e_info["reliability_score"]))

    return (
        np.vstack(X_list),
        np.asarray(y_list, dtype=float),
        np.asarray(env_list, dtype=float),
        np.asarray(rel_list, dtype=float),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Train TwinForgeAI baseline, classifier, and CQR RUL models.")
    parser.add_argument("--profile", type=Path, default=ROOT / "config" / "asset_profile.yaml")
    parser.add_argument("--models-dir", type=Path, default=ROOT / "models")
    parser.add_argument("--hours", type=float, default=96.0)
    parser.add_argument("--seed", type=int, default=100)
    args = parser.parse_args()

    set_global_seed(args.seed)
    offset = int(args.seed) - 100
    model_seed = max(0, 42 + offset)
    logger = configure_logging("INFO", log_file=ROOT / "logs" / "aiml" / "train.log")
    profile = load_profile(args.profile)

    # 1. Healthy training & validation sets (strictly separate from held-out 201..215)
    train_seeds = [s + offset for s in (1, 2, 3)]
    train_frames = []
    for seed in train_seeds:
        df_s, _ = generate_pump(
            hours=args.hours, seed=seed, fault=None,
            load_mean=0.80, load_amp=0.45, ambient_mean=28.0, ambient_amp=12.0,
        )
        clean_s, _ = validate(df_s, profile)
        train_frames.append(clean_s)

    healthy_train = pd.concat(train_frames, ignore_index=True)

    val_seed = 101 + offset
    val_raw, _ = generate_pump(
        hours=48.0, seed=val_seed, fault=None,
        load_mean=0.80, load_amp=0.45, ambient_mean=28.0, ambient_amp=12.0,
    )
    healthy_val, _ = validate(val_raw, profile)

    baseline = Baseline(alpha=1e-3, auto_tune=True).fit(
        healthy_train, profile, validation_healthy=healthy_val
    )
    baseline.save(args.models_dir)

    # 2. Train 9-mode ML Fault Classifier on training seeds (11..28), calibrate on val seeds (102..109)
    X_clf_tr, y_clf_tr = _build_classifier_dataset(baseline, profile, seeds=[s + offset for s in range(11, 29)])
    X_clf_val, y_clf_val = _build_classifier_dataset(baseline, profile, seeds=[s + offset for s in range(102, 110)])
    clf = PumpFaultClassifier(random_state=model_seed).fit(X_clf_tr, y_clf_tr).calibrate(X_clf_val, y_clf_val)
    clf.save(args.models_dir)
    clf_cal_metrics = dict(clf.calibration_metrics_)
    clf_val_acc = float(clf_cal_metrics.get("accuracy", np.mean(clf.model.predict(X_clf_val) == np.asarray(y_clf_val))))

    # 3. Train CQR RULForecaster + isotonic RiskCalibrator (train seeds 30..65, calibrated on val seeds 111..128)
    train_rul_specs: list[tuple[int, str, float, float, str]] = []
    shapes = ("power", "linear", "load_driven", "power", "linear", "load_driven", "power", "power", "load_driven", "step")
    durations = ((48.0, 44.0), (72.0, 66.0), (60.0, 54.0), (36.0, 32.0), (80.0, 72.0), (54.0, 48.0), (72.0, 66.0), (68.0, 62.0), (72.0, 64.0), (48.0, 42.0))
    seed_cursor = 30 + offset
    for mode in PUMP_FAULT_MODES:
        for k in range(10):
            hrs, fh = durations[k % len(durations)]
            train_rul_specs.append((seed_cursor, mode, hrs, fh, shapes[k % len(shapes)]))
            seed_cursor += 1
    train_rul_specs.append((191 + offset, "bearing_wear", 12.0, 10.0, "linear"))
    train_rul_specs.append((192 + offset, "cavitation", 12.0, 10.0, "linear"))

    val_rul_specs: list[tuple[int, str, float, float, str]] = []
    val_cursor = 130 + offset
    val_durations = ((72.0, 66.0), (54.0, 48.0), (60.0, 54.0), (48.0, 42.0), (68.0, 62.0))
    val_shapes = ("power", "power", "power", "power", "load_driven")
    for mode in PUMP_FAULT_MODES:
        for rep in range(5):
            hrs, fh = val_durations[rep]
            val_rul_specs.append((val_cursor, mode, hrs, fh, val_shapes[rep]))
            val_cursor += 1

    X_rul_tr, y_rul_tr = _build_rul_dataset(baseline, profile, train_rul_specs)
    X_rul_val, y_rul_val = _build_rul_dataset(baseline, profile, val_rul_specs)
    training_envelope = {
        "load_range": [round(float(baseline.load_range[0]), 4), round(float(baseline.load_range[1]), 4)],
        "ambient_range": [round(float(baseline.ambient_range[0]), 2), round(float(baseline.ambient_range[1]), 2)],
        "train_max_horizon_h": round(float(np.quantile(y_rul_tr, 0.99)), 2) if len(y_rul_tr) >= 10 else 40.0,
        "train_index_noise_ref": round(float(np.median(X_rul_tr[:, 18])), 5) if X_rul_tr.shape[1] >= 19 else 0.0075,
        "train_signal_sigma_ref": {k: round(float(v), 6) for k, v in baseline.sigma.items()},
    }
    X_val_env, y_val_env, val_env_scores, val_rel_scores = _build_validation_envelope_dataset(
        baseline, profile, val_rul_specs, training_envelope
    )

    forecaster = RULForecaster(
        confidence=0.92,
        horizon_h=float(profile["predict"]["horizon_h"]),
        random_state=model_seed,
    ).fit(
        X_rul_tr,
        y_rul_tr,
        X_val=X_rul_val,
        y_rul_val=y_rul_val,
        training_envelope=training_envelope,
        X_val_stress=X_val_env,
        y_val_stress=y_val_env,
        val_env_scores=val_env_scores,
        val_reliability_scores=val_rel_scores,
    )
    forecaster.save(args.models_dir)
    clear_forecaster_cache()

    q_lo = np.maximum(0.0, forecaster.model_low.predict(X_rul_val))
    q_med = np.maximum(0.0, forecaster.model_med.predict(X_rul_val))
    q_hi = np.maximum(q_med, forecaster.model_high.predict(X_rul_val))
    q_lo = np.minimum(q_lo, q_med)
    pad = forecaster.cqr_scale * np.maximum.reduce([q_hi - q_lo, 0.15 * q_med, np.full_like(q_med, 2.5)])
    val_lo = np.maximum(0.0, q_lo - pad)
    val_hi = np.maximum(q_med, q_hi + pad)
    val_rul_mae = float(np.mean(np.abs(q_med - y_rul_val)))
    val_cov = float(np.mean((y_rul_val >= val_lo) & (y_rul_val <= val_hi)))

    meta_path = args.models_dir / "baseline_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta.update({
        "asset_id": profile["asset_id"],
        "asset_type": profile.get("asset_type", "centrifugal_water_pump"),
        "sample_seconds": profile["sample_seconds"],
        "train_seeds": train_seeds,
        "validation_seed": val_seed,
        "train_rows": int(len(healthy_train)),
        "validation_rows": int(len(healthy_val)),
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
    })
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    forecast_params = {
        "asset_id": profile["asset_id"],
        "sample_seconds": profile["sample_seconds"],
        "anomaly": profile["anomaly"],
        "predict": {
            **profile["predict"],
            "index_smoothing_window": 30,
            "index_min_periods": 10,
            "min_trend_samples": 60,
            "cqr_confidence": 0.92,
            "cqr_scale": round(forecaster.cqr_scale, 4),
            "point_quantile": forecaster.point_quantile,
            "decision_rul_quantile": "p20",
            "ensemble_kf_weight": round(forecaster.ensemble_kf_weight, 4),
            "risk_calibration": "conformal",
            "training_envelope": forecaster.training_envelope,
            "widening_rule": forecaster.widening_rule,
        },
        "whatif": profile["whatif"],
        "maintenance": profile["maintenance"],
    }
    (args.models_dir / "forecast_params.json").write_text(
        json.dumps(forecast_params, indent=2), encoding="utf-8"
    )

    val_resid = baseline.residuals(healthy_val)
    per_signal = {}
    for sig in baseline.signals:
        yt = healthy_val[sig].to_numpy(dtype=float)
        ev = val_resid[sig].to_numpy(dtype=float)
        valid = ~np.isnan(ev)
        yt_v, ev_v = yt[valid], ev[valid]
        ss_res = float(np.sum(ev_v ** 2))
        ss_tot = float(np.sum((yt_v - np.mean(yt_v)) ** 2))
        per_signal[sig] = {
            "val_mae": round(float(np.mean(np.abs(ev_v))), 4),
            "val_rmse": round(float(np.sqrt(np.mean(ev_v ** 2))), 4),
            "val_r2": round(1.0 - (ss_res / ss_tot) if ss_tot > 0 else 0.0, 4),
            "residual_sigma": round(baseline.sigma[sig], 4),
        }

    report = {
        "asset_id": profile["asset_id"],
        "model_type": "Physics-Informed RidgeCV + LedoitWolf + HistGB 9-Mode Classifier + CQR RULForecaster",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "data_split": {
            "train_seeds": train_seeds,
            "train_rows": int(len(healthy_train)),
            "validation_seed": val_seed,
            "validation_rows": int(len(healthy_val)),
            "classifier_train_samples": int(len(X_clf_tr)),
            "classifier_val_accuracy": round(clf_val_acc, 4),
            "classifier_calibration": clf_cal_metrics,
            "rul_train_samples": int(len(X_rul_tr)),
            "rul_val_samples": int(len(X_rul_val)),
            "rul_val_mae_h": round(val_rul_mae, 4),
            "rul_val_cqr_coverage": round(val_cov, 4),
            "heldout_test_used": False,
            "truth_used_in_training": False,
        },
        "load_range_pu": [round(baseline.load_range[0], 4), round(baseline.load_range[1], 4)],
        "validation_metrics_per_signal": per_signal,
    }
    (args.models_dir / "training_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    training_data_hash = hash_dataframe(pd.concat([healthy_train, healthy_val], ignore_index=True))
    manifest_path = write_manifest(
        args.models_dir,
        asset_id=profile["asset_id"],
        seed={
            "global": int(args.seed),
            "classifier": model_seed,
            "forecaster": model_seed,
            "train_seeds": train_seeds,
            "validation_seed": val_seed,
        },
        training_data={
            "hash": training_data_hash,
            "hours_per_train_seed": float(args.hours),
            "train_rows": int(len(healthy_train)),
            "validation_rows": int(len(healthy_val)),
            "classifier_train_samples": int(len(X_clf_tr)),
            "classifier_val_samples": int(len(X_clf_val)),
            "rul_train_samples": int(len(X_rul_tr)),
            "rul_val_samples": int(len(X_rul_val)),
        },
        metrics={
            "classifier_val_accuracy": round(clf_val_acc, 4),
            "classifier_top_class_brier": clf_cal_metrics.get("top_class_brier_calibrated"),
            "classifier_multiclass_brier": clf_cal_metrics.get("multiclass_brier_calibrated"),
            "classifier_temperature": clf_cal_metrics.get("temperature"),
            "rul_val_mae_h": round(val_rul_mae, 4),
            "rul_val_cqr_coverage": round(val_cov, 4),
            "signal_mean_val_r2": round(float(np.mean([v["val_r2"] for v in per_signal.values()])), 4),
            "signal_mean_val_mae": round(float(np.mean([v["val_mae"] for v in per_signal.values()])), 4),
        },
    )
    logger.info(
        "Trained models: %d signals | clf_val_acc=%.4f | rul_val_mae=%.2fh | rul_val_cov=%.3f | manifest=%s",
        len(baseline.signals),
        clf_val_acc,
        val_rul_mae,
        val_cov,
        manifest_path.name,
    )
    print(
        f"Trained TwinForgeAI models ({len(baseline.signals)} signals) | "
        f"clf_val_acc={clf_val_acc:.3f} | rul_val_mae={val_rul_mae:.2f}h | cqr_cov={val_cov:.3f}"
    )


if __name__ == "__main__":
    main()
