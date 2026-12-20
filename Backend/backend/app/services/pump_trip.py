"""Failure cascade and protection trip for a progressively failing pump.

Physical story for bearing wear (what an operator would actually see):
  worn bearing -> shaft play / rubbing -> impeller and wear-ring damage (flow and head fall)
  -> extra friction load -> motor current and winding temperature climb
  -> motor protection trips (overload / over-temperature) and the pump STOPS.

Both engines use this module so the demo behaves the same with `engine: simulated`
and `engine: twinforge`.
"""
from __future__ import annotations

import copy
import time
from typing import Any, Optional

CASCADE_ONSET = 0.45          # secondary damage starts once the bearing is ~45% worn
TRIP_MOTOR_TEMP_C = 85.0      # winding over-temperature protection setpoint

# scenarios that end in a protection trip -> description of the trip
TRIPPABLE: dict[str, dict[str, str]] = {
    "bearing_wear": {
        "component": "bearings",
        "reason": "Motor overload trip: bearing seizure drove winding over-temperature",
        "label": "Bearing seizure, motor overload trip",
    },
}


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def cascade_strength(progress: float) -> float:
    """0 until the bearing is ~45% worn, then rises smoothly to 1 at total failure."""
    return clamp((progress - CASCADE_ONSET) / (1.0 - CASCADE_ONSET)) ** 1.3


def is_trippable(scenario: str) -> bool:
    return scenario in TRIPPABLE


def should_trip(scenario: str, progress: float, motor_temp_c: Optional[float] = None) -> bool:
    if scenario not in TRIPPABLE:
        return False
    return progress >= 1.0 or (motor_temp_c is not None and motor_temp_c >= TRIP_MOTOR_TEMP_C)


def trip_info(scenario: str, tick: int) -> dict[str, Any]:
    meta = TRIPPABLE[scenario]
    return {"component": meta["component"], "reason": meta["reason"], "tick": tick}


def stopped_state(prev: dict[str, Any], *, tick: int, scenario: str, trip: dict[str, Any]) -> dict[str, Any]:
    """State of the pump after the protection relay opened: everything is dead except cooling temperatures."""
    s = copy.deepcopy(prev)
    meta = TRIPPABLE[scenario]
    now_ms = int(time.time() * 1000)
    tel = s["telemetry"]
    amb = float(tel.get("ambient_temp_c") or 28.0)
    for k in ("speed_rpm", "motor_current_a", "flow_m3h", "vibration_mm_s"):
        if k in tel:
            tel[k] = 0.0
    # No pump head any more: discharge settles at the (static) suction pressure, so head = 0, not negative.
    if tel.get("suction_pressure_bar") is not None:
        tel["discharge_pressure_bar"] = tel["suction_pressure_bar"]
    else:
        tel["discharge_pressure_bar"] = 0.0
    if tel.get("bearing_temp_c") is not None:
        tel["bearing_temp_c"] = round(amb + (float(tel["bearing_temp_c"]) - amb) * 0.93, 1)  # cools slowly
    tel["load_pct"] = 0.0

    # The failed chain is dead; unrelated parts keep their last health.
    for c in s["components"]:
        if c["id"] in ("bearings", "impeller", "motor"):
            c["health"], c["risk"], c["status"] = 0.0, 1.0, "critical"
    s.update(
        tick=tick, ts=now_ms, scenario=scenario, status="critical",
        health_score=0.0, risk=1.0,
        rul_hours={"p10": 0.0, "p50": 0.0, "p90": 0.0},
        pump_state="tripped",
        trip={**trip, "ticks_since_trip": max(0, tick - int(trip["tick"]))},
        diagnosis={
            "component": meta["component"], "failure_mode": scenario, "label": meta["label"], "confidence": 0.97,
            "sensor_fault": False,
            "evidence": [
                "Protection relay opened: pump is stopped (0 rpm, 0 A, no flow)",
                "Failure chain: bearings -> shaft and impeller -> motor winding overload",
                trip["reason"],
            ],
        },
        alerts=[{"id": f"trip-{trip['tick']}", "level": "critical", "message": f"PUMP TRIPPED: {trip['reason']}", "ts": now_ms}],
        cycle_ms=0.0,
    )
    return s


def mark_running(state: dict[str, Any]) -> dict[str, Any]:
    state.setdefault("pump_state", "running")
    state.setdefault("trip", None)
    return state


def tripped_recommendation(state: dict[str, Any], failure_usd: float) -> dict[str, Any]:
    return {
        "action": "Pump tripped and stopped: lock out, then inspect and replace bearings and shaft; check impeller wear rings and motor winding before restart",
        "urgency": "critical",
        "component": "bearings",
        "confidence": 0.97,
        "explanation": [
            f"Protection trip: {state['trip']['reason']}",
            "Do NOT restart until the bearing seizure and motor insulation have been inspected",
            "Failure chain: bearing wear -> shaft/impeller damage -> motor overload",
        ],
        "cost_if_ignored_usd": int(failure_usd),
    }
