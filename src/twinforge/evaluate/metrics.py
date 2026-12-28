"""Core evaluation metrics for A1 monitoring, state estimation, localization, and A3 decisions."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np


def _to_bool_array(values: Sequence[Any] | np.ndarray, name: str) -> np.ndarray:
    arr = np.asarray(values, dtype=bool)
    if arr.ndim != 1:
        raise ValueError(f"{name} must be a 1D sequence")
    return arr


def classification_metrics(
    y_true: Sequence[Any] | np.ndarray,
    y_pred: Sequence[Any] | np.ndarray,
    zero_division: float | None = 0.0,
) -> dict[str, int | float | None]:
    """Compute binary classification metrics from boolean or 0/1 sequences.

    Args:
        y_true: Ground-truth binary labels.
        y_pred: Predicted binary labels.
        zero_division: Value to return when a denominator is zero.

    Returns:
        Dictionary with tp, fp, tn, fn, precision, recall, f1, and accuracy.
    """
    true_arr = _to_bool_array(y_true, "y_true")
    pred_arr = _to_bool_array(y_pred, "y_pred")
    if len(true_arr) != len(pred_arr):
        raise ValueError("y_true and y_pred must have the same length")

    tp = int(np.sum(pred_arr & true_arr))
    fp = int(np.sum(pred_arr & ~true_arr))
    tn = int(np.sum(~pred_arr & ~true_arr))
    fn = int(np.sum(~pred_arr & true_arr))
    total = len(true_arr)

    precision = tp / (tp + fp) if (tp + fp) > 0 else zero_division
    recall = tp / (tp + fn) if (tp + fn) > 0 else zero_division
    f1 = (2 * tp) / (2 * tp + fp + fn) if (2 * tp + fp + fn) > 0 else zero_division
    accuracy = (tp + tn) / total if total > 0 else zero_division

    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": float(precision) if precision is not None else None,
        "recall": float(recall) if recall is not None else None,
        "f1": float(f1) if f1 is not None else None,
        "accuracy": float(accuracy) if accuracy is not None else None,
    }


def detection(
    alert: Sequence[Any] | np.ndarray,
    damaged: Sequence[Any] | np.ndarray,
    minutes_per_sample: float = 1.0,
) -> dict[str, float | None]:
    """Evaluate sample-level anomaly detection, delay from onset, and false alarms/day.

    Implements the blueprint A1/PS 7.2 metric specification:
    - precision, recall, f1 (None if denominator is zero)
    - delay_min: minutes from first damaged sample (onset) to first alert at/after onset
    - false_alarms_per_day: rising-edge alerts on healthy samples per healthy day
    """
    if minutes_per_sample <= 0:
        raise ValueError("minutes_per_sample must be positive")

    alert_arr = _to_bool_array(alert, "alert")
    damaged_arr = _to_bool_array(damaged, "damaged")
    if len(alert_arr) != len(damaged_arr):
        raise ValueError("alert and damaged must have the same length")

    tp = int((alert_arr & damaged_arr).sum())
    fp = int((alert_arr & ~damaged_arr).sum())
    fn = int((~alert_arr & damaged_arr).sum())

    precision = float(tp / (tp + fp)) if (tp + fp) else None
    recall = float(tp / (tp + fn)) if (tp + fn) else None
    f1 = float(2 * tp / (2 * tp + fp + fn)) if (2 * tp + fp + fn) else None

    if len(alert_arr) > 1:
        starts = int((alert_arr[1:] & ~alert_arr[:-1] & ~damaged_arr[1:]).sum())
    else:
        starts = 0
    if len(alert_arr) > 0 and alert_arr[0] and not damaged_arr[0]:
        starts += 1

    healthy_days = float((~damaged_arr).sum() * minutes_per_sample / 1440.0)
    delay: float | None = None
    if damaged_arr.any():
        onset = int(np.argmax(damaged_arr))
        hits = np.flatnonzero(alert_arr[onset:])
        delay = float(hits[0] * minutes_per_sample) if len(hits) else None

    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "delay_min": delay,
        "false_alarms_per_day": float(starts / healthy_days) if healthy_days else None,
    }


def brier(prob: Sequence[float] | np.ndarray, outcome: Sequence[Any] | np.ndarray) -> float:
    """Compute the Brier score: mean((prob - outcome)^2)."""
    prob_arr = np.asarray(prob, dtype=float)
    outcome_arr = np.asarray(outcome, dtype=float)
    if prob_arr.shape != outcome_arr.shape or prob_arr.size == 0:
        raise ValueError("prob and outcome must be non-empty and have the same shape")
    return float(np.mean((prob_arr - outcome_arr) ** 2))


def state_estimation_mae(
    estimated: Mapping[str, Sequence[float] | np.ndarray] | Sequence[float] | np.ndarray,
    truth: Mapping[str, Sequence[float] | np.ndarray] | Sequence[float] | np.ndarray,
) -> dict[str, Any]:
    """Compute state estimation MAE per signal and overall (PS 7.1)."""
    if isinstance(estimated, Mapping) and isinstance(truth, Mapping):
        per_signal: dict[str, dict[str, float | int | None]] = {}
        all_errors: list[np.ndarray] = []
        for signal in sorted(set(estimated) & set(truth)):
            est_arr = np.asarray(estimated[signal], dtype=float)
            tru_arr = np.asarray(truth[signal], dtype=float)
            if est_arr.shape != tru_arr.shape:
                raise ValueError(f"Shape mismatch for signal '{signal}'")
            valid = ~np.isnan(est_arr) & ~np.isnan(tru_arr)
            if not np.any(valid):
                per_signal[signal] = {"mae": None, "median_ae": None, "p95_ae": None, "worst_ae": None, "count": 0}
                continue
            errs = np.abs(est_arr[valid] - tru_arr[valid])
            all_errors.append(errs)
            per_signal[signal] = {
                "mae": float(np.mean(errs)),
                "median_ae": float(np.median(errs)),
                "p95_ae": float(np.percentile(errs, 95)),
                "worst_ae": float(np.max(errs)),
                "count": int(errs.size),
            }
        if not all_errors:
            return {"overall_mae": None, "per_signal": per_signal, "count": 0}
        combined = np.concatenate(all_errors)
        return {
            "overall_mae": float(np.mean(combined)),
            "overall_median_ae": float(np.median(combined)),
            "overall_p95_ae": float(np.percentile(combined, 95)),
            "overall_worst_ae": float(np.max(combined)),
            "per_signal": per_signal,
            "count": int(combined.size),
        }

    est_arr = np.asarray(estimated, dtype=float)
    tru_arr = np.asarray(truth, dtype=float)
    if est_arr.shape != tru_arr.shape:
        raise ValueError("estimated and truth must have the same shape")
    valid = ~np.isnan(est_arr) & ~np.isnan(tru_arr)
    if not np.any(valid):
        return {"overall_mae": None, "median_ae": None, "p95_ae": None, "worst_ae": None, "count": 0}
    errs = np.abs(est_arr[valid] - tru_arr[valid])
    return {
        "overall_mae": float(np.mean(errs)),
        "median_ae": float(np.median(errs)),
        "p95_ae": float(np.percentile(errs, 95)),
        "worst_ae": float(np.max(errs)),
        "count": int(errs.size),
    }


def component_state_accuracy(
    predicted_states: Sequence[Any],
    true_states: Sequence[Any],
) -> float | None:
    """Compute fraction of component state labels matching ground truth (PS 7.1)."""
    if len(predicted_states) != len(true_states):
        raise ValueError("predicted_states and true_states must have the same length")
    if not predicted_states:
        return None
    matches = sum(p == t for p, t in zip(predicted_states, true_states))
    return float(matches / len(predicted_states))


def fault_localization_precision_recall(
    predicted_component_sets: Sequence[Sequence[str] | set[str]],
    true_component_sets: Sequence[Sequence[str] | set[str]],
    detected_mask: Sequence[bool] | np.ndarray | None = None,
    run_labels: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Compute set-based localization precision, recall, F1, and exact match across single & multi-fault runs."""
    if len(predicted_component_sets) != len(true_component_sets):
        raise ValueError("predicted_component_sets and true_component_sets must have the same length")
    n_runs = len(true_component_sets)
    if detected_mask is not None and len(detected_mask) != n_runs:
        raise ValueError("detected_mask must match true_component_sets length")
    if run_labels is not None and len(run_labels) != n_runs:
        raise ValueError("run_labels must match true_component_sets length")

    total_tp = 0
    total_fp = 0
    total_fn = 0
    exact_matches = 0
    per_run_prec: list[float] = []
    per_run_rec: list[float] = []
    per_fault: dict[str, dict[str, Any]] = {}
    fault_runs = 0

    for idx, (pred_raw, true_raw) in enumerate(zip(predicted_component_sets, true_component_sets)):
        p_set = {str(c) for c in pred_raw if c}
        t_set = {str(c) for c in true_raw if c and str(c) != "none"}
        if not t_set:
            continue
        if detected_mask is not None and not bool(detected_mask[idx]):
            continue
        fault_runs += 1
        tp = len(p_set & t_set)
        fp = len(p_set - t_set)
        fn = len(t_set - p_set)
        total_tp += tp
        total_fp += fp
        total_fn += fn
        if p_set == t_set:
            exact_matches += 1
        prec_i = float(tp / len(p_set)) if p_set else 0.0
        rec_i = float(tp / len(t_set))
        f1_i = float(2 * prec_i * rec_i / (prec_i + rec_i)) if (prec_i + rec_i) > 0 else 0.0
        per_run_prec.append(prec_i)
        per_run_rec.append(rec_i)
        if run_labels is not None:
            per_fault[str(run_labels[idx])] = {
                "predicted": sorted(p_set),
                "true": sorted(t_set),
                "precision": round(prec_i, 4),
                "recall": round(rec_i, 4),
                "f1": round(f1_i, 4),
                "exact_match": bool(p_set == t_set),
            }

    micro_prec = float(total_tp / (total_tp + total_fp)) if (total_tp + total_fp) > 0 else (0.0 if fault_runs else None)
    micro_rec = float(total_tp / (total_tp + total_fn)) if (total_tp + total_fn) > 0 else (0.0 if fault_runs else None)
    micro_f1 = (
        float(2 * micro_prec * micro_rec / (micro_prec + micro_rec))
        if (micro_prec is not None and micro_rec is not None and (micro_prec + micro_rec) > 0)
        else (0.0 if fault_runs else None)
    )
    macro_prec = float(np.mean(per_run_prec)) if per_run_prec else None
    macro_rec = float(np.mean(per_run_rec)) if per_run_rec else None
    exact_acc = float(exact_matches / fault_runs) if fault_runs > 0 else None
    return {
        "evaluated_runs": fault_runs,
        "tp_components": total_tp,
        "fp_components": total_fp,
        "fn_components": total_fn,
        "exact_matches": exact_matches,
        "exact_match_accuracy": round(exact_acc, 4) if exact_acc is not None else None,
        "micro_precision": round(micro_prec, 4) if micro_prec is not None else None,
        "micro_recall": round(micro_rec, 4) if micro_rec is not None else None,
        "micro_f1": round(micro_f1, 4) if micro_f1 is not None else None,
        "macro_precision": round(macro_prec, 4) if macro_prec is not None else None,
        "macro_recall": round(macro_rec, 4) if macro_rec is not None else None,
        "per_fault": per_fault,
    }


def fault_localization_accuracy(
    predicted_sources: Sequence[str | None],
    true_sources: Sequence[str | None],
    detected_mask: Sequence[bool] | np.ndarray | None = None,
) -> dict[str, int | float | None]:
    """Compute fault localization accuracy over detected fault runs (PS 7.2)."""
    if len(predicted_sources) != len(true_sources):
        raise ValueError("predicted_sources and true_sources must have the same length")
    if detected_mask is None:
        mask = [p is not None and t is not None and t != "none" for p, t in zip(predicted_sources, true_sources)]
    else:
        if len(detected_mask) != len(true_sources):
            raise ValueError("detected_mask must match true_sources length")
        mask = [bool(m) and (t is not None and t != "none") for m, t in zip(detected_mask, true_sources)]

    detected_count = sum(mask)
    correct_count = sum(
        1 for p, t, m in zip(predicted_sources, true_sources, mask) if m and p == t
    )
    accuracy = float(correct_count / detected_count) if detected_count > 0 else None
    return {
        "total_runs": len(true_sources),
        "detected_faults": detected_count,
        "correct_localizations": correct_count,
        "accuracy": accuracy,
    }


def whatif_decision_metrics(
    predicted_outcome: Sequence[float] | np.ndarray,
    simulated_outcome: Sequence[float] | np.ndarray,
    downtime_run_to_failure_h: float,
    downtime_planned_h: float,
    repair_cost: float,
    failure_cost: float,
    failure_occurred: bool = False,
    maintenance_time_h: float | None = None,
    failure_time_h: float | None = None,
    response_time_ms: float | None = None,
    target_response_ms: float = 2000.0,
) -> dict[str, float | bool | None]:
    """Compute A3 what-if fidelity, downtime avoided, and cost efficiency metrics (PS 7.4)."""
    pred_arr = np.asarray(predicted_outcome, dtype=float)
    sim_arr = np.asarray(simulated_outcome, dtype=float)
    if pred_arr.shape != sim_arr.shape or pred_arr.size == 0:
        raise ValueError("predicted_outcome and simulated_outcome must be non-empty with equal shape")

    outcome_mae = float(np.mean(np.abs(pred_arr - sim_arr)))

    maintained_before_failure: bool | None = None
    timing_margin_h: float | None = None
    if maintenance_time_h is not None and failure_time_h is not None:
        timing_margin_h = float(failure_time_h - maintenance_time_h)
        maintained_before_failure = timing_margin_h > 0.0

    # Enforce strict logical consistency: if maintenance happens at/after failure
    # (`timing_margin_h <= 0`), an unplanned failure occurred and downtime was NOT avoided.
    effective_failure = bool(
        failure_occurred or (maintained_before_failure is False)
    )
    actual_downtime_h = float(
        downtime_run_to_failure_h if effective_failure else downtime_planned_h
    )
    downtime_avoided = float(max(0.0, downtime_run_to_failure_h - actual_downtime_h))
    total_cost = float(repair_cost + (failure_cost if effective_failure else 0.0))
    cost_saved = float(failure_cost - total_cost)

    within_target: bool | None = None
    if response_time_ms is not None:
        within_target = float(response_time_ms) <= target_response_ms

    return {
        "outcome_mae": outcome_mae,
        "failure_occurred": effective_failure,
        "actual_downtime_h": actual_downtime_h,
        "downtime_avoided_h": downtime_avoided,
        "total_cost": total_cost,
        "cost_saved_vs_run_to_failure": cost_saved,
        "timing_margin_h": timing_margin_h,
        "maintained_before_failure": maintained_before_failure,
        "response_time_ms": float(response_time_ms) if response_time_ms is not None else None,
        "within_target": within_target,
    }
