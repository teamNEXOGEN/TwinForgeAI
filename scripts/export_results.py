"""Export A3 what-if metrics and consolidated performance_summary.md."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge import Engine
from twinforge.decide import optimize_maintenance_timing
from twinforge.evaluate import (
    build_evaluation_report,
    format_markdown_summary,
    save_json_report,
    save_markdown_report,
    whatif_decision_metrics,
)
from twinforge.simulate import generate_pump
from twinforge.utils import Timer
from twinforge.whatif import compare_scenarios


def main() -> None:
    res_dir = ROOT / "results"
    eng = Engine()
    df, truth = generate_pump(
        hours=42, seed=202, fault="bearing_wear", onset_h=18, fail_h=66, shape="load_driven"
    )
    for i in range(0, len(df), 30):
        eng.ingest(df.iloc[i : i + 30].to_dict("records"))

    fc = eng.forecast("bearing")
    with Timer() as elapsed:
        cmp = compare_scenarios(
            eng.state.snapshot(),
            component="bearing",
            rate_per_h=fc["rate_per_h"],
            baseline=eng.baseline,
            profile=eng.profile,
            scenarios={
                "whatif_load_increase": {"load_factor": 1.3},
                "whatif_temperature_rise": {"ambient_delta": 12.0},
                "whatif_delayed_maintenance": {"ambient_delta": 8.0, "repair_at_h": 36},
            },
        )
    response_ms = elapsed.elapsed_ms

    # Independent counterfactual ground-truth run continuing from hour 42 to 66 for outcome_mae
    df_full, truth_full = generate_pump(
        hours=66, seed=202, fault="bearing_wear", onset_h=18, fail_h=66, shape="load_driven"
    )
    true_future_damage = [
        float(truth_full["damage"].iloc[42 * 60 + h * 60 - 1]) for h in range(1, 21)
    ]
    pred_future_index = cmp["baseline"]["index_path"][1:21]
    opt = optimize_maintenance_timing(
        eng.state.snapshot()["components"]["bearing"]["index"],
        fc["rate_per_h"],
        eng.profile["maintenance"],
        horizon_h=48,
    )
    fail_h_est = fc["rul_h"] if fc["rul_h"] is not None else 24.0
    decision_m = whatif_decision_metrics(
        predicted_outcome=pred_future_index,
        simulated_outcome=true_future_damage,
        downtime_run_to_failure_h=24.0,
        downtime_planned_h=4.0,
        repair_cost=float(eng.profile["maintenance"]["repair_cost"]),
        failure_cost=float(eng.profile["maintenance"]["failure_cost"]),
        failure_occurred=False,
        maintenance_time_h=float(opt["optimal_repair_at_h"]),
        failure_time_h=float(fail_h_est),
        response_time_ms=response_ms,
    )
    a3_payload = {"comparison": cmp, "optimal_schedule": {k: v for k, v in opt.items() if k != "candidates"}, "decision_metrics": decision_m}
    save_json_report(a3_payload, res_dir / "metrics_a3_whatif.json")

    def _load_opt(name: str) -> dict | None:
        p = res_dir / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() and p.stat().st_size > 0 else None

    report = build_evaluation_report(
        a1_monitoring=_load_opt("metrics_a1_monitoring.json"),
        a2_prediction=_load_opt("metrics_a2_prediction.json"),
        a3_whatif=a3_payload,
        robustness=_load_opt("metrics_robustness.json"),
        latency=_load_opt("latency_benchmark.json"),
        fault_localization=_load_opt("fault_localization_accuracy.json"),
        stress_tests=None,
        metadata={
            "runs": 10,
            "seeds": list(range(201, 211)),
            "tuned_on": "validation (seeds 101..128)",
            "limitations": [
                "Evaluated on synthetic centrifugal pump telemetry with randomized +/-15% run parameters across all 9 pump fault modes.",
                "What-if load^3 and +2%/degC laws are chosen engineering assumptions.",
            ],
        },
    )
    md = format_markdown_summary(report)
    save_markdown_report(md, res_dir / "performance_summary.md")
    print("Exported A3 what-if metrics and performance_summary.md.")


if __name__ == "__main__":
    main()
