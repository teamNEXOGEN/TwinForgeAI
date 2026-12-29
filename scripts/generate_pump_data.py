"""Generate synthetic pump training, validation, held-out, replay, and truth CSVs."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import pandas as pd

from twinforge.simulate import generate_pump, run_scenario
from twinforge.utils import configure_logging


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate TwinForgeAI centrifugal pump datasets.")
    parser.add_argument("--hours", type=float, default=72.0, help="Duration per scenario in hours.")
    args = parser.parse_args()

    logger = configure_logging("INFO", log_file=ROOT / "logs" / "aiml" / "generate_pump_data.log")
    synth_dir = ROOT / "data" / "synthetic"
    replay_dir = ROOT / "data" / "replay"
    truth_dir = ROOT / "data" / "truth"
    for d in (synth_dir, replay_dir, truth_dir):
        d.mkdir(parents=True, exist_ok=True)

    # 1. Healthy training seeds (cover full load & ambient envelope)
    for idx, seed in enumerate((1, 2, 3), start=1):
        df, _ = generate_pump(
            hours=args.hours,
            seed=seed,
            fault=None,
            load_mean=0.80,
            load_amp=0.45,
            ambient_mean=28.0,
            ambient_amp=12.0,
        )
        out = synth_dir / f"healthy_train_seed00{idx}.csv"
        df.to_csv(out, index=False)
        logger.info("Wrote %s (%d rows)", out.relative_to(ROOT), len(df))

    # 2. Separate validation & held-out healthy runs
    val_df, _ = generate_pump(
        hours=48.0, seed=101, fault=None,
        load_mean=0.80, load_amp=0.45, ambient_mean=28.0, ambient_amp=12.0,
    )
    val_df.to_csv(synth_dir / "validation_seed101.csv", index=False)

    test_df, _ = generate_pump(hours=args.hours, seed=201, fault=None)
    test_df.to_csv(synth_dir / "heldout_test_seed201.csv", index=False)

    # 3. Replay scenarios & separated ground-truth files
    replay_map = [
        ("normal_operation", "scenario_normal.csv", None, 10),
        ("high_load_normal", "scenario_high_load_normal.csv", None, 11),
        ("bearing_wear", "scenario_bearing_wear.csv", "truth_bearing_wear.csv", 201),
        ("cavitation", "scenario_cavitation.csv", "truth_cavitation.csv", 202),
        ("overheating", "scenario_overheating.csv", "truth_overheating.csv", 203),
        ("seal_leakage", "scenario_seal_leakage.csv", "truth_seal_leakage.csv", 204),
        ("sudden_fault", "scenario_sudden_fault.csv", None, 301),
        ("sensor_dropout", "scenario_sensor_fault.csv", None, 402),
        ("historical_failure_replay", "scenario_historical_failure.csv", "truth_historical_failure.csv", 501),
        ("extreme_weather", "scenario_extreme_weather.csv", None, 404),
    ]
    for scen_name, replay_file, truth_file, seed in replay_map:
        df_s, truth_s = run_scenario(scen_name, hours=args.hours, seed=seed)
        df_s.to_csv(replay_dir / replay_file, index=False)
        if truth_file is not None:
            truth_s.to_csv(truth_dir / truth_file, index=False)
        logger.info("Generated scenario '%s' -> %s", scen_name, replay_file)

    # 4. Sample maintenance history
    maint = pd.DataFrame([
        {"ts": "2026-12-20T09:00:00", "component": "bearing", "work": "bearing lubrication"},
        {"ts": "2026-12-25T14:30:00", "component": "mechanical_seal", "work": "seal flush inspection"},
    ])
    maint.to_csv(ROOT / "data" / "maintenance_history.csv", index=False)
    logger.info("Dataset generation complete.")
    print("Generated synthetic, replay, truth, and maintenance datasets.")


if __name__ == "__main__":
    main()
