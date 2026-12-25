"""Historical failure replay: determine whether the digital twin would have warned earlier."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any


DEFAULT_FIXED_SCADA_THRESHOLDS: dict[str, tuple[str, float]] = {
    "vibration": ("high", 4.5),
    "bearing_temp": ("high", 68.0),
    "motor_temp": ("high", 80.0),
    "suction_pressure": ("low", 1.1),
    "discharge_pressure": ("low", 5.5),
    "flow_rate": ("low", 35.0),
    "motor_current": ("high", 28.0),
    "seal_leakage": ("high", 10.0),
}


def _parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def _check_fixed_threshold(
    signals: Mapping[str, Any],
    thresholds: Mapping[str, tuple[str, float]],
) -> tuple[str, float, float] | None:
    """Return `(signal, measured_value, limit)` for the first breached fixed threshold, or None."""
    if not isinstance(signals, Mapping):
        return None
    for sig, spec in thresholds.items():
        entry = signals.get(sig)
        if not isinstance(entry, Mapping):
            continue
        raw_val = entry.get("value")
        if raw_val is None:
            continue
        try:
            val = float(raw_val)
        except (TypeError, ValueError):
            continue
        direction, limit = spec
        breached = val <= float(limit) if direction == "low" else val >= float(limit)
        if breached:
            return sig, val, float(limit)
    return None


def replay_historical_failure(
    snapshots: Sequence[Mapping[str, Any]],
    component: str,
    failure_timestamp: str,
    required_lead_time_h: float = 12.0,
    index_warning_threshold: float = 0.15,
    fixed_thresholds: Mapping[str, tuple[str, float]] | None = None,
) -> dict[str, Any]:
    """Audit historical snapshots to check if the twin warned before failure and fixed-threshold alarms."""
    fail_dt = _parse_iso(failure_timestamp)
    thresholds = fixed_thresholds or DEFAULT_FIXED_SCADA_THRESHOLDS
    first_alert_ts: str | None = None
    first_degradation_ts: str | None = None
    threshold_alarm_ts: str | None = None
    threshold_alarm_signal: str | None = None
    threshold_alarm_value: float | None = None
    threshold_alarm_limit: float | None = None
    timeline: list[dict[str, Any]] = []

    for snap in snapshots:
        ts_str = str(snap.get("timestamp", ""))
        if not ts_str:
            continue
        ts_dt = _parse_iso(ts_str)
        comps = snap.get("components", {})
        comp = comps.get(component, {}) if isinstance(comps, Mapping) else {}
        alert = bool(comp.get("alert", False))
        index_val = float(comp.get("index", 0.0) or 0.0)
        health_val = float(comp.get("health", 100.0) or 100.0)

        signals = snap.get("signals", {})
        breach = _check_fixed_threshold(signals, thresholds)
        if breach is not None and threshold_alarm_ts is None:
            sig_name, sig_val, sig_limit = breach
            threshold_alarm_ts = ts_str
            threshold_alarm_signal = sig_name
            threshold_alarm_value = round(sig_val, 3)
            threshold_alarm_limit = float(sig_limit)

        sig_values: dict[str, float] = {}
        if isinstance(signals, Mapping):
            for s_key, s_obj in signals.items():
                if isinstance(s_obj, Mapping) and s_obj.get("value") is not None:
                    try:
                        sig_values[s_key] = round(float(s_obj["value"]), 3)
                    except (TypeError, ValueError):
                        pass

        timeline.append(
            {
                "timestamp": ts_str,
                "health": health_val,
                "index": index_val,
                "alert": alert,
                "threshold_alarm": breach is not None,
                "data_quality": comp.get("data_quality", "unknown"),
                "signals": sig_values,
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

    threshold_lead_h: float | None = None
    if threshold_alarm_ts is not None:
        threshold_lead_h = (fail_dt - _parse_iso(threshold_alarm_ts)).total_seconds() / 3600.0

    earlier_than_threshold_h: float | None = None
    warned_earlier_callout: str | None = None
    if earliest_ts is not None and threshold_alarm_ts is not None:
        delta_h = (_parse_iso(threshold_alarm_ts) - _parse_iso(earliest_ts)).total_seconds() / 3600.0
        earlier_than_threshold_h = round(delta_h, 2)
        if earlier_than_threshold_h > 0:
            warned_earlier_callout = f"warned {earlier_than_threshold_h:g} h earlier than the threshold alarm"
        elif earlier_than_threshold_h == 0:
            warned_earlier_callout = "warned at the same time as the threshold alarm"
        else:
            warned_earlier_callout = f"warned {abs(earlier_than_threshold_h):g} h after the threshold alarm"

    warned_earlier = lead_time_h is not None and lead_time_h > 0.0
    actionable = lead_time_h is not None and lead_time_h >= float(required_lead_time_h)

    return {
        "component": component,
        "failure_timestamp": failure_timestamp,
        "first_alert_timestamp": first_alert_ts,
        "first_degradation_timestamp": first_degradation_ts,
        "earliest_warning_timestamp": earliest_ts,
        "threshold_alarm_timestamp": threshold_alarm_ts,
        "threshold_alarm_signal": threshold_alarm_signal,
        "threshold_alarm_value": threshold_alarm_value,
        "threshold_alarm_limit": threshold_alarm_limit,
        "warning_lead_time_h": round(lead_time_h, 2) if lead_time_h is not None else None,
        "alert_lead_time_h": round(alert_lead_h, 2) if alert_lead_h is not None else None,
        "threshold_lead_time_h": round(threshold_lead_h, 2) if threshold_lead_h is not None else None,
        "earlier_than_threshold_h": earlier_than_threshold_h,
        "warned_earlier_callout": warned_earlier_callout,
        "warned_earlier": warned_earlier,
        "actionable_before_lead_time": actionable,
        "required_lead_time_h": float(required_lead_time_h),
        "timeline": timeline,
    }
