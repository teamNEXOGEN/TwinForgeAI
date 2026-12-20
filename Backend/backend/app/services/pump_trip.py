"""Failure cascade and protection trip for a progressively failing pump.

Real pumps do not keep running once a critical part is gone. Each fault ends with the protection
system stopping the machine:

  bearing_wear : worn bearing -> shaft rubbing -> impeller damage + motor overload -> motor trips
  overheating  : winding over-temperature -> insulation breakdown -> thermal protection opens
  cavitation   : vapour bubbles erode the impeller -> violent vibration / low flow -> pump shuts down
  seal_leakage : mechanical seal wears -> leak grows -> pump KEEPS RUNNING with a critical alert;
                 it is shut down (leak shutdown, not a protection trip) only at total failure

Both engines use this module, so the demo behaves the same with `engine: simulated` and `engine: twinforge`.
"""
from __future__ import annotations

import copy
import time
from typing import Any, Optional

CASCADE_ONSET = 0.45          # secondary damage starts once the root part is ~45% gone
ROOT_DEAD_HEALTH = 0.02       # root component this unhealthy = destroyed -> trip

# scenario -> trip description.
#   component : root cause component          dead  : components that are destroyed when the pump trips
#   temp_limit: motor winding trip setpoint, C (None = no temperature rule)
TRIPPABLE: dict[str, dict[str, Any]] = {
    "bearing_wear": {
        "component": "bearings",
        "dead": ("bearings", "impeller", "motor"),
        "temp_limit": 85.0,
        "kind": "trip",
        "reason": "Motor overload trip: bearing seizure drove winding over-temperature",
        "label": "Bearing seizure, motor overload trip",
        "chain": "Failure chain: bearing wear -> shaft and impeller damage -> motor overload",
        "action": "Pump tripped and stopped: lock out, then inspect and replace bearings and shaft; check impeller wear rings and motor winding before restart",
    },
    "overheating": {
        "component": "motor",
        "dead": ("motor",),
        "temp_limit": 70.0,
        "kind": "trip",
        "reason": "Motor thermal protection trip: winding over-temperature and insulation failure",
        "label": "Winding over-temperature, motor thermal trip",
        "chain": "Failure chain: winding overheating -> insulation breakdown -> thermal protection opened",
        "action": "Pump tripped and stopped: lock out, let the motor cool, then test winding insulation and check the cooling fan and ventilation before restart",
    },
    "cavitation": {
        "component": "impeller",
        "dead": ("impeller",),
        "temp_limit": None,
        "kind": "trip",
        "reason": "Pump shutdown on low flow and severe vibration: cavitation has destroyed the impeller",
        "label": "Impeller cavitation damage, low-flow trip",
        "chain": "Failure chain: low suction pressure -> cavitation -> impeller erosion -> flow collapse",
        "action": "Pump tripped and stopped: lock out, clear the suction strainer and valve, then inspect the impeller for pitting before restart",
    },
    "seal_leakage": {
        "component": "seal",
        "dead": ("seal",),
        "temp_limit": None,
        "kind": "shutdown",
        "health_trip": False,   # a leaking seal at 0% health does not stop the pump by itself
        "reason": "Leak shutdown: mechanical seal failed, heavy leakage (stopped to prevent flooding and bearing damage)",
        "label": "Mechanical seal failure, leakage shutdown",
        "chain": "Failure chain: seal face wear -> leakage -> loss of discharge pressure and flow",
        "action": "Pump shut down: isolate and drain the pump, replace the mechanical seal and check shaft sleeve wear before restart",
    },
}
# secondary effects that feed back into other sensors (applied by the engines before estimation)
CASCADES = {"bearing_wear", "overheating"}


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def cascade_strength(progress: float) -> float:
    """0 until the root part is ~45% gone, then rises smoothly to 1 at total failure."""
    return clamp((progress - CASCADE_ONSET) / (1.0 - CASCADE_ONSET)) ** 1.3


def is_trippable(scenario: str) -> bool:
    return scenario in TRIPPABLE


def should_trip(
    scenario: str,
    progress: float,
    motor_temp_c: Optional[float] = None,
    components: Optional[list[dict[str, Any]]] = None,
) -> bool:
    meta = TRIPPABLE.get(scenario)
    if meta is None:
        return False
    if progress >= 1.0:
        return True
    limit = meta["temp_limit"]
    if limit is not None and motor_temp_c is not None and motor_temp_c >= limit:
        return True
    if components:
        root = next((c for c in components if c["id"] == meta["component"]), None)
        if root is not None and meta.get("health_trip", True) and root["health"] <= ROOT_DEAD_HEALTH:
            return True
    return False


def trip_info(scenario: str, tick: int) -> dict[str, Any]:
    meta = TRIPPABLE[scenario]
    return {"component": meta["component"], "reason": meta["reason"], "tick": tick, "kind": meta.get("kind", "trip")}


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

    # The failed parts are dead; unrelated parts keep their last health.
    for c in s["components"]:
        if c["id"] in meta["dead"]:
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
            "evidence": [("Pump shut down after seal failure (0 rpm, 0 A, no flow)" if meta.get("kind") == "shutdown" else "Protection relay opened: pump is stopped (0 rpm, 0 A, no flow)"), meta["chain"], trip["reason"]],
        },
        alerts=[{"id": f"trip-{trip['tick']}", "level": "critical", "message": f"{'PUMP SHUT DOWN' if meta.get('kind') == 'shutdown' else 'PUMP TRIPPED'}: {trip['reason']}", "ts": now_ms}],
        cycle_ms=0.0,
    )
    return s


def mark_running(state: dict[str, Any]) -> dict[str, Any]:
    state.setdefault("pump_state", "running")
    state.setdefault("trip", None)
    return state


def tripped_recommendation(state: dict[str, Any], failure_usd: float) -> dict[str, Any]:
    meta = TRIPPABLE.get(state.get("scenario", ""), TRIPPABLE["bearing_wear"])
    return {
        "action": meta["action"],
        "urgency": "critical",
        "component": meta["component"],
        "confidence": 0.97,
        "explanation": [
            f"{'Leak shutdown' if meta.get('kind') == 'shutdown' else 'Protection trip'}: {state['trip']['reason']}",
            "Do NOT restart until the cause has been found and repaired",
            meta["chain"],
        ],
        "cost_if_ignored_usd": int(failure_usd),
    }
