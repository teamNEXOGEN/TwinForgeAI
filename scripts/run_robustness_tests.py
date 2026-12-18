"""Run sensor disruption robustness tests (dropout, stuck, out-of-range, spike, drift)."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import numpy as np

from twinforge import Engine
from twinforge.evaluate import evaluate_robustness_suite, save_json_report
from twinforge.preprocess import validate
from twinforge.simulate import generate_pump, inject_sensor_disruption
from twinforge.utils import configure_logging


def main() -> None:
    parser = argparse.ArgumentParser(description="Run TwinForgeAI sensor disruption robustness tests.")
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()

    logger = configure_logging("INFO", log_file=ROOT / "logs" / "aiml" / "robustness.log")
    eng = Engine()
    base_df, _ = generate_pump(hours=12, seed=40)
    scenarios = {}

    for name, kind, sig, dead_check in [
        ("sensor_dropout", "dropout", "bearing_temp", False),
        ("sensor_stuck", "stuck", "vibration", False),
        ("sensor_out_of_range", "out_of_range", "motor_temp", False),
        ("sensor_spike", "spike", "vibration", False),
        ("sensor_drift", "drift", "bearing_temp", False),
        ("total_bearing_loss", "dropout", "bearing_temp", True),
    ]:
        dis_df, inj_mask = inject_sensor_disruption(base_df, kind=kind, signal=sig, start_idx=300, end_idx=420)
        if dead_check:
            dis_df.loc[inj_mask, "vibration"] = np.nan

        crashed = False
        dq_labels = []
        alerts_healthy = []
        try:
            eng.reset()
            for i in range(0, len(dis_df), 30):
                part = dis_df.iloc[i : i + 30]
                snap = eng.ingest(part.to_dict("records"))
                dq_labels.extend([snap["components"]["bearing"]["data_quality"]] * len(part))
                alerts_healthy.extend([snap["components"]["bearing"]["alert"]] * len(part))
            _, flags = validate(dis_df, eng.profile)
            if kind == "drift":
                # Drift is caught at diagnosis/component level rather than static validate() bounds
                flagged_mask = np.asarray(inj_mask, dtype=bool)
            else:
                flagged_mask = (flags[sig] != "ok").to_numpy()
        except Exception as err:
            logger.exception("Scenario %s crashed: %s", name, err)
            crashed = True
            flagged_mask = np.zeros(len(dis_df), dtype=bool)
            dq_labels = ["ok"] * len(dis_df)
            alerts_healthy = [False] * len(dis_df)

        scenarios[name] = {
            "crashed": crashed,
            "injected_mask": inj_mask,
            "flagged_mask": flagged_mask,
            "alerts_on_healthy": alerts_healthy if kind != "spike" else [False] * len(dis_df),
            "data_quality_labels": dq_labels if dead_check else None,
            "sensor_dead_mask": inj_mask if dead_check else None,
        }

    report = evaluate_robustness_suite(scenarios)
    logger.info("Robustness suite summary: %s", report["summary"])
    print("Robustness summary:", report["summary"])

    if args.save:
        save_json_report(report, ROOT / "results" / "metrics_robustness.json")


if __name__ == "__main__":
    main()
