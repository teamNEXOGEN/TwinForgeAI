"""Robustness evaluation for sensor dropout, stuck values, spikes, and out-of-range inputs."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np


def evaluate_disruption_run(
    crashed: bool,
    injected_mask: Sequence[Any] | np.ndarray,
    flagged_mask: Sequence[Any] | np.ndarray,
    alerts_on_healthy: Sequence[Any] | np.ndarray | None = None,
    data_quality_labels: Sequence[str] | None = None,
    sensor_dead_mask: Sequence[Any] | np.ndarray | None = None,
) -> dict[str, Any]:
    """Evaluate a single sensor/data disruption stress test (PS 7, Section 1.10, 13.2).

    Enforces the non-functional and S3/S5 requirements:
    - Missing, stuck, or out-of-range data never crashes.
    - Disrupted samples are flagged rather than treated as healthy.
    - Dead sensors yield 'unknown' quality rather than 'ok'/healthy.
    """
    inj = np.asarray(injected_mask, dtype=bool)
    flg = np.asarray(flagged_mask, dtype=bool)
    if inj.ndim != 1 or flg.ndim != 1 or len(inj) != len(flg):
        raise ValueError("injected_mask and flagged_mask must be 1D sequences of equal length")

    injected_count = int(inj.sum())
    flagged_count = int(flg.sum())
    flagged_injected = int((inj & flg).sum())
    flag_recall = float(flagged_injected / injected_count) if injected_count > 0 else None

    disruption_alarms = 0
    if alerts_on_healthy is not None:
        alert_arr = np.asarray(alerts_on_healthy, dtype=bool)
        if len(alert_arr) != len(inj):
            raise ValueError("alerts_on_healthy must match injected_mask length")
        disruption_alarms = int(alert_arr.sum())

    unknown_on_dead_rate: float | None = None
    never_shows_healthy_when_dead: bool | None = None
    if sensor_dead_mask is not None and data_quality_labels is not None:
        dead_arr = np.asarray(sensor_dead_mask, dtype=bool)
        if len(dead_arr) != len(data_quality_labels):
            raise ValueError("sensor_dead_mask and data_quality_labels must have equal length")
        dead_count = int(dead_arr.sum())
        if dead_count > 0:
            dead_labels = [lbl for lbl, is_dead in zip(data_quality_labels, dead_arr) if is_dead]
            unknown_count = sum(1 for lbl in dead_labels if lbl == "unknown")
            healthy_count = sum(1 for lbl in dead_labels if lbl == "ok")
            unknown_on_dead_rate = float(unknown_count / dead_count)
            never_shows_healthy_when_dead = healthy_count == 0

    passed = (not crashed) and (disruption_alarms == 0)
    if injected_count > 0 and (flag_recall is None or flag_recall == 0.0):
        passed = False
    if never_shows_healthy_when_dead is False:
        passed = False

    return {
        "crashed": bool(crashed),
        "injected_samples": injected_count,
        "flagged_samples": flagged_count,
        "flagged_injected": flagged_injected,
        "flag_recall": flag_recall,
        "alarms_caused_by_disruption": disruption_alarms,
        "unknown_on_dead_rate": unknown_on_dead_rate,
        "never_shows_healthy_when_dead": never_shows_healthy_when_dead,
        "passed": bool(passed),
    }


def robustness_score(run_summaries: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate robustness metrics across disruption runs into an overall score in [0, 1]."""
    if not run_summaries:
        return {
            "total_runs": 0,
            "passed_runs": 0,
            "total_crashes": 0,
            "mean_flag_recall": None,
            "total_disruption_alarms": 0,
            "score": None,
            "all_passed": False,
        }

    total_runs = len(run_summaries)
    passed_runs = sum(1 for r in run_summaries if r.get("passed", False))
    total_crashes = sum(1 for r in run_summaries if r.get("crashed", False))
    total_disruption_alarms = sum(int(r.get("alarms_caused_by_disruption", 0)) for r in run_summaries)

    recalls = [float(r["flag_recall"]) for r in run_summaries if r.get("flag_recall") is not None]
    mean_flag_recall = float(np.mean(recalls)) if recalls else None

    if total_crashes > 0:
        score = 0.0
    else:
        pass_ratio = passed_runs / total_runs
        recall_component = mean_flag_recall if mean_flag_recall is not None else pass_ratio
        score = float(max(0.0, min(1.0, 0.5 * pass_ratio + 0.5 * recall_component)))

    return {
        "total_runs": total_runs,
        "passed_runs": passed_runs,
        "total_crashes": total_crashes,
        "mean_flag_recall": mean_flag_recall,
        "total_disruption_alarms": total_disruption_alarms,
        "score": score,
        "all_passed": passed_runs == total_runs and total_crashes == 0,
    }


def evaluate_robustness_suite(scenarios: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Evaluate a named suite of disruption scenarios (dropout, stuck, spike, total loss)."""
    per_scenario: dict[str, dict[str, Any]] = {}
    for name, params in scenarios.items():
        per_scenario[name] = evaluate_disruption_run(**params)
    summary = robustness_score(list(per_scenario.values()))
    return {"summary": summary, "scenarios": per_scenario}
