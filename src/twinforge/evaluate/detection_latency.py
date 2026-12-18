"""Detection delay, false-alarm episode rate, and warning lead-time metrics."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np


def detection_delay(
    alert: Sequence[Any] | np.ndarray,
    damaged: Sequence[Any] | np.ndarray,
    minutes_per_sample: float = 1.0,
) -> float | None:
    """Return minutes from fault onset (first damaged sample) to first alert at/after onset."""
    if minutes_per_sample <= 0:
        raise ValueError("minutes_per_sample must be positive")

    alert_arr = np.asarray(alert, dtype=bool)
    damaged_arr = np.asarray(damaged, dtype=bool)
    if alert_arr.ndim != 1 or damaged_arr.ndim != 1 or len(alert_arr) != len(damaged_arr):
        raise ValueError("alert and damaged must be 1D sequences of equal length")

    if not damaged_arr.any():
        return None
    onset = int(np.argmax(damaged_arr))
    hits = np.flatnonzero(alert_arr[onset:])
    return float(hits[0] * minutes_per_sample) if len(hits) else None


def false_alarm_episodes(
    alert: Sequence[Any] | np.ndarray,
    damaged: Sequence[Any] | np.ndarray,
    minutes_per_sample: float = 1.0,
) -> dict[str, int | float | None]:
    """Count false-alarm episodes during healthy periods and rate per healthy day."""
    if minutes_per_sample <= 0:
        raise ValueError("minutes_per_sample must be positive")

    alert_arr = np.asarray(alert, dtype=bool)
    damaged_arr = np.asarray(damaged, dtype=bool)
    if alert_arr.ndim != 1 or damaged_arr.ndim != 1 or len(alert_arr) != len(damaged_arr):
        raise ValueError("alert and damaged must be 1D sequences of equal length")

    starts = int((alert_arr[1:] & ~alert_arr[:-1] & ~damaged_arr[1:]).sum()) if len(alert_arr) > 1 else 0
    if len(alert_arr) > 0 and alert_arr[0] and not damaged_arr[0]:
        starts += 1

    healthy_samples = int((~damaged_arr).sum())
    healthy_days = float(healthy_samples * minutes_per_sample / 1440.0)
    rate = float(starts / healthy_days) if healthy_days > 0 else None

    return {
        "episodes": starts,
        "healthy_days": healthy_days,
        "false_alarms_per_day": rate,
    }


def detection_lead_time(
    alert_or_warning: Sequence[Any] | np.ndarray | float | None,
    failed_or_failure: Sequence[Any] | np.ndarray | float | None,
    minutes_per_sample: float = 1.0,
    onset: Sequence[Any] | np.ndarray | None = None,
    maintenance_lead_time_h: float | None = None,
) -> dict[str, float | bool | None]:
    """Compute warning lead time before failure (PS 7.3, Section 1.4).

    Supports either:
    - Boolean 1D arrays `(warning_series, failed_series)` sampled every `minutes_per_sample`, or
    - Scalar times in hours `(first_warning_h, failure_time_h)`.

    Lead time = failure_time - first_valid_warning. Positive values mean the warning
    arrived before critical failure.
    """
    if np.isscalar(alert_or_warning) or alert_or_warning is None:
        if alert_or_warning is None or failed_or_failure is None or not np.isscalar(failed_or_failure):
            return {
                "lead_time_h": None,
                "lead_time_min": None,
                "detected_before_failure": False,
                "actionable": None,
            }
        lead_h = float(failed_or_failure) - float(alert_or_warning)
        actionable = (lead_h >= maintenance_lead_time_h) if maintenance_lead_time_h is not None else None
        return {
            "lead_time_h": lead_h,
            "lead_time_min": lead_h * 60.0,
            "detected_before_failure": lead_h > 0.0,
            "actionable": actionable,
        }

    if minutes_per_sample <= 0:
        raise ValueError("minutes_per_sample must be positive")

    warn_arr = np.asarray(alert_or_warning, dtype=bool)
    fail_arr = np.asarray(failed_or_failure, dtype=bool)
    if warn_arr.ndim != 1 or fail_arr.ndim != 1 or len(warn_arr) != len(fail_arr):
        raise ValueError("alert_or_warning and failed_or_failure must be 1D sequences of equal length")

    if not fail_arr.any():
        return {
            "lead_time_h": None,
            "lead_time_min": None,
            "detected_before_failure": False,
            "actionable": None,
        }

    fail_idx = int(np.argmax(fail_arr))
    start_idx = 0
    if onset is not None:
        onset_arr = np.asarray(onset, dtype=bool)
        if len(onset_arr) != len(warn_arr):
            raise ValueError("onset must have the same length as alert_or_warning")
        if onset_arr.any():
            start_idx = int(np.argmax(onset_arr))

    hits = np.flatnonzero(warn_arr[start_idx:])
    if len(hits) == 0:
        return {
            "lead_time_h": None,
            "lead_time_min": None,
            "detected_before_failure": False,
            "actionable": False if maintenance_lead_time_h is not None else None,
        }

    first_warn_idx = start_idx + int(hits[0])
    lead_min = float((fail_idx - first_warn_idx) * minutes_per_sample)
    lead_h = lead_min / 60.0
    actionable = (lead_h >= maintenance_lead_time_h) if maintenance_lead_time_h is not None else None

    return {
        "lead_time_h": lead_h,
        "lead_time_min": lead_min,
        "detected_before_failure": lead_min > 0.0,
        "actionable": actionable,
    }
