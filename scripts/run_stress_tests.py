"""Execute required stress tests S1-S7 (Blueprint Section 13.3) against Engine."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import numpy as np

from twinforge import Engine
from twinforge.evaluate import evaluate_stress_tests, save_markdown_report
from twinforge.preprocess import validate
from twinforge.simulate import generate_pump, run_scenario
from twinforge.utils import configure_logging


def _feed(eng: Engine, df, chunk: int = 30) -> dict:
    eng.reset()
    snap = {}
    for i in range(0, len(df), chunk):
        snap = eng.ingest(df.iloc[i : i + chunk].to_dict("records"))
    return snap


def main() -> None:
    parser = argparse.ArgumentParser(description="Execute TwinForgeAI stress tests S1-S7.")
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()

    logger = configure_logging("INFO", log_file=ROOT / "logs" / "aiml" / "stress_test.log")
    eng = Engine()
    results: dict[str, dict] = {}

    # S1: Sudden offset on bearing
    df_s1, _ = run_scenario("sudden_fault", hours=36, seed=301)
    snap_s1 = _feed(eng, df_s1)
    results["S1"] = {
        "passed": bool(snap_s1["components"]["bearing"]["alert"]),
        "details": f"bearing alert={snap_s1['components']['bearing']['alert']}",
    }

    # S2: Gradual degradation sequence -> index & risk rise, RUL falls before failure
    df_s2, _ = generate_pump(hours=60, seed=302, fault="bearing_wear", onset_h=12, fail_h=58)
    _feed(eng, df_s2.iloc[:2400])  # hour 40
    fc_early = eng.forecast("bearing")
    for i in range(2400, 3000, 30):  # advance to hour 50
        snap_s2 = eng.ingest(df_s2.iloc[i : i + 30].to_dict("records"))
    fc_late = eng.forecast("bearing")
    results["S2"] = {
        "passed": (
            snap_s2["components"]["bearing"]["index"] > 0.15
            and fc_early["status"] == "degrading"
            and fc_late["status"] == "degrading"
            and fc_late["rul_h"] < fc_early["rul_h"]
        ),
        "details": f"rul_40h={fc_early['rul_h']:.1f}h, rul_50h={fc_late['rul_h']:.1f}h, index={snap_s2['components']['bearing']['index']}",
    }

    # S3: Sensor lost -> unknown and CHECK_SENSORS
    df_s3, _ = generate_pump(hours=6, seed=303)
    df_s3.loc[200:, ["vibration", "bearing_temp"]] = np.nan
    snap_s3 = _feed(eng, df_s3)
    adv_s3 = eng.advise("bearing")
    results["S3"] = {
        "passed": snap_s3["components"]["bearing"]["data_quality"] == "unknown" and adv_s3["action"] == "CHECK_SENSORS",
        "details": f"quality={snap_s3['components']['bearing']['data_quality']}, action={adv_s3['action']}",
    }

    # S4: Heavy load, healthy -> no alert
    df_s4, _ = run_scenario("high_load_normal", hours=24, seed=304)
    snap_s4 = _feed(eng, df_s4)
    results["S4"] = {
        "passed": not any(c["alert"] for c in snap_s4["components"].values()),
        "details": f"alerts={[k for k, v in snap_s4['components'].items() if v['alert']]}",
    }

    # S5: Stuck and out-of-range flagged
    df_s5, _ = generate_pump(hours=2, seed=305)
    df_s5.loc[40:60, "vibration"] = 2.5
    df_s5.loc[80, "bearing_temp"] = 999.0
    _, flags_s5 = validate(df_s5, eng.profile)
    results["S5"] = {
        "passed": flags_s5.loc[55, "vibration"] == "stuck" and flags_s5.loc[80, "bearing_temp"] == "out_of_range",
        "details": f"vib={flags_s5.loc[55, 'vibration']}, temp={flags_s5.loc[80, 'bearing_temp']}",
    }

    # S6: Old timestamps rejected
    df_s6, _ = generate_pump(hours=1, seed=306)
    _feed(eng, df_s6)
    rejected = False
    try:
        eng.ingest(df_s6.to_dict("records"))
    except ValueError:
        rejected = True
    results["S6"] = {"passed": rejected, "details": f"old_timestamp_rejected={rejected}"}

    # S7: Extreme ambient & load what-if (load_factor=1.5 from high load pushes beyond training range)
    df_s7, _ = generate_pump(hours=40, seed=307, fault="bearing_wear", onset_h=10, fail_h=60, load_mean=1.15, load_amp=0.10)
    _feed(eng, df_s7)
    res_s7 = eng.what_if("bearing", load_factor=1.5, ambient_delta=15.0)
    results["S7"] = {
        "passed": res_s7["modified"]["extrapolating"] and res_s7["modified"]["peak_index"] >= res_s7["baseline"]["peak_index"],
        "details": f"load={res_s7['modified']['load']}, extrapolating={res_s7['modified']['extrapolating']}, peak={res_s7['modified']['peak_index']}",
    }

    summary = evaluate_stress_tests(results)
    logger.info("Stress tests passed: %d/%d", summary["passed"], summary["total_required"])
    print(f"Stress tests passed: {summary['passed']}/{summary['total_required']}")

    if args.save:
        lines = [
            "# Stress Test Report (S1–S7)",
            "",
            "| ID | Description | Passed | Details |",
            "|---|---|---|---|",
        ]
        for tid, info in summary["tests"].items():
            lines.append(f"| {tid} | {info['description']} | {info['passed']} | {info['details']} |")
        save_markdown_report("\n".join(lines) + "\n", ROOT / "results" / "stress_test_report.md")


if __name__ == "__main__":
    main()
