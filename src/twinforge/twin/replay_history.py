"""Historical failure replay: determine whether the digital twin would have warned earlier."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any


def _parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def replay_historical_failure(
    snapshots: Sequence[Mapping[str, Any]],
    component: str,
    failure_timestamp: str,
    required_lead_time_h: float = 12.0,
    index_warning_threshold: float = 0.15,
) -> dict[str, Any]:
    """Audit historical snapshots to check if the twin warned before failure."""
    fail_dt = _parse_iso(failure_timestamp)
    first_alert_ts: str | None = None
    first_degradation_ts: str | None = None
    timeline: list[dict[str, Any]] = []

    for snap in snapshots:
        ts_str = str(snap.get("timestamp", ""))
        if not ts_str:
            continue
        ts_dt = _parse_iso(ts_str)
        comp = snap.get("components", {}).get(component, {})
        alert = bool(comp.get("alert", False))
        index_val = float(comp.get("index", 0.0) or 0.0)
        health_val = float(comp.get("health", 100.0) or 100.0)

        timeline.append(
            {
                "timestamp": ts_str,
                "health": health_val,
                "index": index_val,
                "alert": alert,
                "data_quality": comp.get("data_quality", "unknown"),
            }
        )

        if ts_dt <= fail_dt:
            if alert and first_alert_ts is None:
                first_alert_ts = ts_str
            if index_val >= index_warning_threshold and first_degradation_ts is None:
                first_degradation_ts = ts_str

    earliest_ts = first_alert_ts or first_degradation_ts
    if first_alert_ts and first_degradation_ts:
        earliest_ts = (
            first_alert_ts
            if _parse_iso(first_alert_ts) <= _parse_iso(first_degradation_ts)
            else first_degradation_ts
        )

    lead_time_h: float | None = None
    if earliest_ts is not None:
        lead_time_h = (fail_dt - _parse_iso(earliest_ts)).total_seconds() / 3600.0

    alert_lead_h: float | None = None
    if first_alert_ts is not None:
        alert_lead_h = (fail_dt - _parse_iso(first_alert_ts)).total_seconds() / 3600.0

    warned_earlier = lead_time_h is not None and lead_time_h > 0.0
    actionable = lead_time_h is not None and lead_time_h >= float(required_lead_time_h)

    return {
        "component": component,
        "failure_timestamp": failure_timestamp,
        "first_alert_timestamp": first_alert_ts,
        "first_degradation_timestamp": first_degradation_ts,
        "earliest_warning_timestamp": earliest_ts,
        "warning_lead_time_h": round(lead_time_h, 2) if lead_time_h is not None else None,
        "alert_lead_time_h": round(alert_lead_h, 2) if alert_lead_h is not None else None,
        "warned_earlier": warned_earlier,
        "actionable_before_lead_time": actionable,
        "required_lead_time_h": float(required_lead_time_h),
        "timeline": timeline,
    }
