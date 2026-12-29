"""Evaluation report assembly and Markdown/JSON export for PS Section 10 and Section 13."""

from __future__ import annotations

from collections.abc import Mapping
import json
from pathlib import Path
from typing import Any


REQUIRED_STRESS_TESTS: dict[str, str] = {
    "S1": "Abnormal condition: sudden offset on one component -> Alert on that component",
    "S2": "Degradation sequence -> Index, risk rise; RUL falls before failure",
    "S3": "Sensor/data disruption: sensor lost -> Unknown and CHECK_SENSORS, not healthy",
    "S4": "Heavy load, healthy -> No alert",
    "S5": "Stuck and out-of-range values -> Flagged and ignored",
    "S6": "Old timestamps -> Rejected",
    "S7": "Extreme ambient what-if -> Consistent change, extrapolation noted",
}


def evaluate_stress_tests(results: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Summarize stress-test outcomes for S1-S7 (Blueprint Section 13.3)."""
    summary: dict[str, dict[str, Any]] = {}
    for test_id, description in REQUIRED_STRESS_TESTS.items():
        entry = dict(results.get(test_id, {}))
        passed = bool(entry.get("passed", False)) if test_id in results else False
        summary[test_id] = {
            "description": description,
            "executed": test_id in results,
            "passed": passed,
            "details": entry.get("details", ""),
        }

    executed_count = sum(1 for item in summary.values() if item["executed"])
    passed_count = sum(1 for item in summary.values() if item["passed"])
    return {
        "total_required": len(REQUIRED_STRESS_TESTS),
        "executed": executed_count,
        "passed": passed_count,
        "all_passed": passed_count == len(REQUIRED_STRESS_TESTS),
        "tests": summary,
    }


def build_evaluation_report(
    a1_monitoring: Mapping[str, Any] | None = None,
    a2_prediction: Mapping[str, Any] | None = None,
    a3_whatif: Mapping[str, Any] | None = None,
    robustness: Mapping[str, Any] | None = None,
    latency: Mapping[str, Any] | None = None,
    fault_localization: Mapping[str, Any] | None = None,
    stress_tests: Mapping[str, Any] | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a unified evaluation report with honesty metadata (seeds, runs, limitations)."""
    meta = dict(metadata or {})
    meta.setdefault("runs", None)
    meta.setdefault("seeds", [])
    meta.setdefault("tuned_on", "validation")
    meta.setdefault("limitations", [])

    return {
        "a1_monitoring": dict(a1_monitoring) if a1_monitoring is not None else {},
        "a2_prediction": dict(a2_prediction) if a2_prediction is not None else {},
        "a3_whatif": dict(a3_whatif) if a3_whatif is not None else {},
        "robustness": dict(robustness) if robustness is not None else {},
        "latency": dict(latency) if latency is not None else {},
        "fault_localization": dict(fault_localization) if fault_localization is not None else {},
        "stress_tests": dict(stress_tests) if stress_tests is not None else {},
        "metadata": meta,
    }


def _fmt(val: Any, digits: int = 4) -> str:
    if val is None:
        return "N/A"
    if isinstance(val, float):
        return f"{val:.{digits}f}"
    return str(val)


def format_markdown_summary(report: Mapping[str, Any]) -> str:
    """Format an evaluation report into Markdown tables matching Section 13.4."""
    lines: list[str] = ["# TwinForgeAI Evaluation Summary", ""]

    a1 = report.get("a1_monitoring", {})
    if a1:
        lines += [
            "## A1 — Detection and Diagnosis",
            "",
            "| Scenario | Precision | Recall | F1 | False alarms/day | Delay (min) |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        items = a1.items() if all(isinstance(v, Mapping) for v in a1.values()) else [("summary", a1)]
        for name, m in items:
            lines.append(
                f"| {name} | {_fmt(m.get('precision'))} | {_fmt(m.get('recall'))} | "
                f"{_fmt(m.get('f1'))} | {_fmt(m.get('false_alarms_per_day'))} | {_fmt(m.get('delay_min'), 1)} |"
            )
        lines.append("")

    a2 = report.get("a2_prediction", {})
    if a2:
        lines += [
            "## A2 — Failure Prediction & RUL",
            "",
            "| Scenario | Lead time (h) | RUL MAE early | RUL MAE late | Coverage | Missed rate | Brier |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        items = a2.items() if all(isinstance(v, Mapping) for v in a2.values()) else [("summary", a2)]
        for name, m in items:
            lines.append(
                f"| {name} | {_fmt(m.get('lead_time_h'), 2)} | {_fmt(m.get('rul_mae_early'), 2)} | "
                f"{_fmt(m.get('rul_mae_late'), 2)} | {_fmt(m.get('coverage'))} | "
                f"{_fmt(m.get('missed_failure_rate'))} | {_fmt(m.get('brier_score'))} |"
            )
        lines.append("")

    a3 = report.get("a3_whatif", {})
    if a3:
        pol = a3.get("policy_comparison", {})
        table = pol.get("table", []) if isinstance(pol, Mapping) else []
        if table:
            lines += [
                "## A3 — Maintenance Policy Comparison (Held-Out Test Seeds)",
                "",
                "| Policy | Episodes | Total Cost | Avg Cost | Total Downtime (h) | Unplanned Failures | Prevented Failure Rate |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
            for row in table:
                lines.append(
                    f"| {row.get('policy')} | {row.get('episodes')} | {_fmt(row.get('total_cost'), 2)} | "
                    f"{_fmt(row.get('avg_cost_per_episode'), 2)} | {_fmt(row.get('total_downtime_h'), 1)} | "
                    f"{row.get('unplanned_failures')} | {_fmt(row.get('prevented_failure_rate'), 3)} |"
                )
            lines.append("")

    lat = report.get("latency", {})
    if lat:
        lines += [
            "## Latency Benchmarks",
            "",
            "| Measure | Median (ms) | 95th percentile (ms) | Worst (ms) | Target (ms) | Pass |",
            "|---|---:|---:|---:|---:|---|",
        ]
        for name, m in lat.items():
            if not isinstance(m, Mapping):
                continue
            lines.append(
                f"| {name} | {_fmt(m.get('median_ms'), 2)} | {_fmt(m.get('p95_ms'), 2)} | "
                f"{_fmt(m.get('worst_ms'), 2)} | {_fmt(m.get('target_ms'), 1)} | {m.get('within_target')} |"
            )
        lines.append("")

    stress = report.get("stress_tests", {})
    tests = stress.get("tests", {}) if isinstance(stress, Mapping) else {}
    if tests:
        lines += [
            "## Stress Tests (S1–S7)",
            "",
            "| ID | Description | Executed | Passed | Details |",
            "|---|---|---|---|---|",
        ]
        for tid, t in tests.items():
            lines.append(
                f"| {tid} | {t.get('description', '')} | {t.get('executed')} | "
                f"{t.get('passed')} | {t.get('details', '')} |"
            )
        lines.append("")

    meta = report.get("metadata", {})
    if meta:
        lines += [
            "## Evaluation Scope & Limitations",
            "",
            f"- Runs: {meta.get('runs')}",
            f"- Seeds: {meta.get('seeds')}",
            f"- Tuned on: {meta.get('tuned_on')}",
        ]
        for lim in meta.get("limitations", []):
            lines.append(f"- Limitation: {lim}")
        lines.append("")

    return "\n".join(lines)


def save_json_report(data: Mapping[str, Any], path: str | Path) -> Path:
    """Write an evaluation report dictionary to JSON."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    return out_path


def save_markdown_report(content: str, path: str | Path) -> Path:
    """Write a Markdown evaluation summary to disk."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding="utf-8")
    return out_path
