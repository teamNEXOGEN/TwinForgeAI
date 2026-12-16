"""Train the Ridge healthy baseline and save model artifacts to models/."""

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

from twinforge.preprocess import validate
from twinforge.profile import load_profile
from twinforge.simulate import generate_pump
from twinforge.state import Baseline
from twinforge.utils import configure_logging, set_global_seed


def main() -> None:
    parser = argparse.ArgumentParser(description="Train TwinForgeAI healthy baseline model.")
    parser.add_argument("--profile", type=Path, default=ROOT / "config" / "asset_profile.yaml")
    parser.add_argument("--models-dir", type=Path, default=ROOT / "models")
    parser.add_argument("--hours", type=float, default=96.0)
    args = parser.parse_args()

    set_global_seed(100)
    logger = configure_logging("INFO", log_file=ROOT / "logs" / "aiml" / "train.log")
    profile = load_profile(args.profile)

    train_seeds = [1, 2, 3]
    train_frames = []
    for seed in train_seeds:
        df_s, _ = generate_pump(
            hours=args.hours, seed=seed, fault=None,
            load_mean=0.80, load_amp=0.45, ambient_mean=28.0, ambient_amp=12.0,
        )
        clean_s, _ = validate(df_s, profile)
        train_frames.append(clean_s)

    healthy_train = pd.concat(train_frames, ignore_index=True)

    val_seed = 101
    val_raw, _ = generate_pump(
        hours=48.0, seed=val_seed, fault=None,
        load_mean=0.80, load_amp=0.45, ambient_mean=28.0, ambient_amp=12.0,
    )
    healthy_val, _ = validate(val_raw, profile)

    baseline = Baseline(alpha=1e-3).fit(healthy_train, profile, validation_healthy=healthy_val)
    baseline.save(args.models_dir)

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
            "theilsen_confidence": 0.90,
            "monte_carlo_draws": 2000,
        },
        "whatif": profile["whatif"],
        "maintenance": profile["maintenance"],
    }
    (args.models_dir / "forecast_params.json").write_text(
        json.dumps(forecast_params, indent=2), encoding="utf-8"
    )

    val_exp = baseline.expected(healthy_val)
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
        "model_type": "Ridge(alpha=1e-3) + Theil-Sen trend forecaster",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "data_split": {
            "train_seeds": train_seeds,
            "train_rows": int(len(healthy_train)),
            "validation_seed": val_seed,
            "validation_rows": int(len(healthy_val)),
            "heldout_test_used": False,
            "truth_used_in_training": False,
        },
        "load_range_pu": [round(baseline.load_range[0], 4), round(baseline.load_range[1], 4)],
        "validation_metrics_per_signal": per_signal,
    }
    (args.models_dir / "training_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    logger.info("Saved Ridge baseline for %d signals to %s", len(baseline.signals), args.models_dir)
    print(f"Trained baseline for {profile['asset_id']} ({len(baseline.signals)} signals).")


if __name__ == "__main__":
    main()
