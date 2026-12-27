"""Built-in simulated engine: a physics-flavoured pump + an honest estimation pipeline.

Pipeline per tick:  reading -> quality flags -> load-conditioned baseline -> residuals ->
anomaly score -> fault severity vs functional limits -> diagnosis -> component health ->
trend/RUL with uncertainty -> risk -> status -> recommendation.

HONESTY RULE (PS 4.5): the estimator in `process()` only ever sees the measured sensor values,
load and ambient temperature. The simulator's ground truth (fault progress, true RUL) is
written to a separate `TruthLog` that is read ONLY by the evaluation endpoints.

The same interface (`EngineProtocol` in engine_service.py) is what the AiMl `src/twinforge`
engine must implement to replace this one (settings: engine: twinforge).
"""
from __future__ import annotations

import math
import random
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np

from ..schemas.telemetry import SENSOR_KEYS
from .pump_trip import cascade_strength, should_trip, stopped_state, trip_info, tripped_recommendation
from .scenario_catalog import list_scenario_metadata, list_scenario_names, load_scenario_catalog

# ---- constants ---------------------------------------------------------------
HOURS_PER_TICK = 8.0        # time compression: one tick stands for 8 operating hours
FAULT_TICKS = 90            # ticks for a progressive fault to go from 0 to failure
SAMPLE_SECONDS = 1.0        # one tick = one telemetry sample interval
Z_DEVIATION = 3.5           # |z| above which a sensor counts as deviating
DEADBAND_Z = 1.5            # noise dead-band removed before computing severity
CORROBORATE_Z = 2.0         # smoothed partner shift (sigmas) that corroborates a deviating sensor
SIG_Z = 2.5                 # smoothed shift that counts a signature sensor as 'present' in a diagnosis
Z_WINDOW = 8
HYSTERESIS = 0.05           # risk must fall this far below a threshold before a status steps down
DRIFT_TICKS = 20            # lone-sensor deviation this long with no corroboration => drift
STUCK_SAMPLES = 8           # identical consecutive samples => stuck
EWMA_ALPHA = 0.5
RISK_EXPONENT = 1.7         # risk = severity ** 1.7  (0.5 -> ~0.31, 0.81 -> ~0.70)
TREND_WINDOW = 25
NOISE_REL = 0.012           # healthy measurement noise, fraction of value

# Functional limit: deviation from expected at which the component can no longer do its job.
LIMITS = {
    "vibration_mm_s": 5.0,
    "bearing_temp_c": 15.0,
    "motor_current_a": 8.0,
    "suction_pressure_bar": 0.8,
    "discharge_pressure_bar": 1.0,
    "flow_m3h": 15.0,
}
SENSOR_LABEL = {
    "vibration_mm_s": ("Vibration", "mm/s"),
    "bearing_temp_c": ("Bearing temp", "°C"),
    "motor_current_a": ("Motor current", "A"),
    "discharge_pressure_bar": ("Discharge pressure", "bar"),
    "suction_pressure_bar": ("Suction pressure", "bar"),
    "flow_m3h": ("Flow", "m³/h"),
}

# Failure-mode signatures: (sensor, direction of deviation). Each deviates by its limit at failure.
FAULTS: dict[str, dict[str, Any]] = {
    "bearing_wear": {"component": "bearings", "label": "Bearing wear", "sig": [("vibration_mm_s", +1), ("bearing_temp_c", +1)],
                     "signature": ["vibration_mm_s rises", "bearing_temp_c rises slowly"]},
    "cavitation": {"component": "impeller", "label": "Cavitation", "sig": [("suction_pressure_bar", -1), ("vibration_mm_s", +1), ("flow_m3h", -1)],
                   "signature": ["suction_pressure_bar drops", "vibration_mm_s noisy", "flow_m3h unstable"]},
    "overheating": {"component": "motor", "label": "Motor overheating", "sig": [("bearing_temp_c", +1), ("motor_current_a", +1)],
                    "signature": ["bearing_temp_c rises", "motor_current_a rises"]},
    "seal_leakage": {"component": "seal", "label": "Seal leakage", "sig": [("discharge_pressure_bar", -1), ("flow_m3h", -1)],
                     "signature": ["discharge_pressure_bar sags", "flow_m3h slowly drops"]},
}
SENSOR_SCENARIOS = {"sensor_stuck": "vibration_mm_s", "sensor_dropout": "bearing_temp_c", "sensor_drift": "bearing_temp_c"}
SCENARIOS = ["normal_operation", "high_load_normal", "bearing_wear", "cavitation", "overheating", "seal_leakage",
             "sensor_stuck", "sensor_dropout", "sensor_drift"]

COMPONENTS = [("motor", "Motor"), ("bearings", "Bearings"), ("impeller", "Impeller"), ("seal", "Mechanical seal"), ("casing", "Casing / volute")]
BASE_HEALTH = {"motor": 0.96, "bearings": 0.97, "impeller": 0.96, "seal": 0.95, "casing": 0.97}
COMP_TO_FAULT = {v["component"]: k for k, v in FAULTS.items()}

GRAPH = {
    "nodes": [{"id": c, "label": n if c != "seal" else "Mech. seal"} for c, n in COMPONENTS],
    "edges": [{"from": "motor", "to": "bearings", "label": "torque"}, {"from": "bearings", "to": "impeller", "label": "shaft"},
              {"from": "impeller", "to": "casing", "label": "flow"}, {"from": "seal", "to": "casing", "label": "sealing"},
              {"from": "bearings", "to": "seal", "label": "alignment"}],
}


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _physics(load: float, ambient: float) -> dict[str, float]:
    """Healthy pump behaviour. Mildly non-linear on purpose, so the linear baseline has real model error."""
    return {
        "vibration_mm_s": 1.6 + 0.008 * load + 0.00003 * load ** 2,
        "bearing_temp_c": 40 + 0.30 * load + 0.0006 * (load - 60) ** 2 + 0.5 * (ambient - 28),
        "motor_current_a": 15 + 0.43 * load,
        "discharge_pressure_bar": 5.6 - 0.006 * load - 0.00001 * load ** 2,
        "suction_pressure_bar": 1.7 - 0.0002 * (load - 60),
        "flow_m3h": 40 + 1.3 * load - 0.002 * (load - 60) ** 2,
    }


class Baseline:
    """Load-conditioned expectation: per-sensor linear model of (load, ambient), trained on healthy data."""

    def __init__(self, seed: int, n: int = 600):
        rng = random.Random(seed + 1)
        rows, ys = [], {k: [] for k in SENSOR_KEYS}
        for _ in range(n):
            load, amb = rng.uniform(25, 100), rng.uniform(12, 40)
            phys = _physics(load, amb)
            rows.append([1.0, load, amb - 28])
            for k in SENSOR_KEYS:
                ys[k].append(phys[k] * (1 + rng.gauss(0, NOISE_REL)))
        X = np.array(rows)
        self.coef: dict[str, np.ndarray] = {}
        self.sigma: dict[str, float] = {}
        for k in SENSOR_KEYS:
            y = np.array(ys[k])
            beta, *_ = np.linalg.lstsq(X, y, rcond=None)
            self.coef[k] = beta
            self.sigma[k] = max(float(np.std(y - X @ beta)), 1e-4)  # healthy residual spread, incl. model error

    def predict(self, load: float, ambient: float) -> dict[str, float]:
        x = np.array([1.0, load, ambient - 28])
        return {k: float(self.coef[k] @ x) for k in SENSOR_KEYS}


def _trend(points: list[tuple[int, float]]) -> tuple[float, float, int]:
    """OLS slope, its standard error and n for (tick, severity) points."""
    n = len(points)
    if n < 3:
        return 0.0, float("inf"), n
    xs = np.array([p[0] for p in points], float)
    ys = np.array([p[1] for p in points], float)
    xm, ym = xs.mean(), ys.mean()
    sxx = float(((xs - xm) ** 2).sum())
    if sxx == 0:
        return 0.0, float("inf"), n
    slope = float(((xs - xm) * (ys - ym)).sum() / sxx)
    resid = ys - (ym + slope * (xs - xm))
    var = float((resid ** 2).sum() / max(n - 2, 1))
    return slope, math.sqrt(var / sxx), n


# ---- ground truth (evaluation only) -----------------------------------------------
class TruthLog:
    """What the simulator KNOWS. Never read by the estimator; only by evaluation endpoints."""

    def __init__(self, size: int = 5000):
        self.rows: deque[dict] = deque(maxlen=size)
        self.episodes: dict[int, dict] = {}

    def clear(self) -> None:
        self.rows.clear()
        self.episodes.clear()

    def add(
        self,
        *,
        tick,
        episode,
        scenario,
        truth_rul,
        progress,
        fault_active,
        pred,
        detected,
        warned,
        has_rul: bool = True,
        twin_hours: Optional[float] = None,
        risk: Optional[float] = None,
    ):
        self.rows.append({
            "tick": tick,
            "episode": episode,
            "scenario": scenario,
            "truth_rul": truth_rul,
            "progress": progress,
            "fault_active": fault_active,
            "p10": pred["p10"],
            "p50": pred["p50"],
            "p90": pred["p90"],
            "detected": detected,
            "warned": warned,
            "has_rul": has_rul,
            "twin_hours": twin_hours,
            "risk": risk,
        })
        ep = self.episodes.get(episode)
        if ep is None and fault_active:
            ep = self.episodes[episode] = {
                "start": tick,
                "start_h": twin_hours,
                "first_detect": None,
                "first_detect_h": None,
                "first_warn": None,
                "first_warn_h": None,
            }
        if ep:
            if detected and ep["first_detect"] is None and progress >= 0.0:
                ep["first_detect"] = tick
                ep["first_detect_h"] = twin_hours
            if warned and ep["first_warn"] is None:
                ep["first_warn"] = tick
                ep["first_warn_h"] = twin_hours

    def mark_failed(self, episode: int, fail_h: float) -> None:
        """Lock actual episode failure time once simulated damage or trip reaches limit."""
        ep = self.episodes.setdefault(
            episode,
            {"start": 0, "start_h": None, "first_detect": None, "first_detect_h": None, "first_warn": None, "first_warn_h": None},
        )
        if ep.get("actual_fail_h") is not None:
            return
        eff = float(fail_h)
        ep["actual_fail_h"] = eff
        for r in self.rows:
            if r.get("episode") == episode and r.get("twin_hours") is not None:
                rem = eff - float(r["twin_hours"])
                r["truth_rul"] = max(0.0, rem)
                if rem <= 0.0:
                    r["has_rul"] = False


@dataclass
class _Sim:
    tick: int = 0
    scenario: str = "normal_operation"
    start: int = 0
    episode: int = 0
    held: Optional[float] = None


class SimulatedEngine:
    def __init__(self, seed: int = 42, history_size: int = 600, costs: Optional[dict] = None, thresholds: Optional[dict] = None):
        self.seed = seed
        self.costs = costs or {"planned_maintenance_usd": 4200, "planned_downtime_hours": 6, "failure_usd": 18000, "failure_downtime_hours": 48}
        self.thr = thresholds or {"warning_risk": 0.30, "critical_risk": 0.70}
        self.baseline = Baseline(seed)
        self._trip: Optional[dict] = None
        self.truth = TruthLog()
        self._history: deque[dict] = deque(maxlen=history_size)
        self.sim = _Sim()
        self._last_telemetry: dict[str, float] = {}
        self._scheduled_repairs: list[dict[str, Any]] = []
        self._executed_repairs: list[dict[str, Any]] = []
        self.reset()

    # ---- lifecycle -------------------------------------------------------------
    @property
    def episode(self) -> int:
        return self.sim.episode

    def engine_info(self) -> dict[str, Any]:
        twin_h = round(self.sim.tick * HOURS_PER_TICK, 4)
        twin_dt = datetime(2027, 1, 1, tzinfo=timezone.utc) + timedelta(hours=twin_h)
        scenario_h = round(max(0, self.sim.tick - self.sim.start) * HOURS_PER_TICK, 4)
        iso = twin_dt.isoformat()
        return {
            "engine_mode": "fallback",
            "is_fallback": True,
            "forecaster_loaded": False,
            "model_versions": {
                "baseline": "physics-fallback",
                "classifier": "signature-rule",
                "forecaster": "theilsen-fallback",
            },
            "twin_clock": iso,
            "twin_time": {"iso": iso, "hours": scenario_h},
        }

    def scenarios(self, include_extended: bool = True) -> list[str]:
        return list_scenario_names(include_extended=include_extended)

    def scenario_metadata(self, include_extended: bool = True) -> list[dict[str, Any]]:
        return list_scenario_metadata(include_extended=include_extended)

    def calibration_status(self) -> dict[str, Any]:
        return {
            "calibrated": False,
            "calibrated_at": None,
            "sample_count": 0,
            "window_hours": None,
            "load_range": None,
            "ambient_range": None,
            "refusal_reason": "Fallback engine uses fixed physics equations; switch to twinforge to calibrate.",
        }

    def calibrate(
        self,
        rows: list[dict] | None = None,
        *,
        min_samples: int = 120,
        min_load_span: float = 0.08,
        force: bool = False,
    ) -> dict[str, Any]:
        raise ValueError("Calibration requires the twinforge AI/ML engine; fallback mode cannot fit a baseline.")

    def _reset_estimators(self) -> None:
        self._sev: dict[str, float] = {f: 0.0 for f in FAULTS}
        self._dev_run: dict[str, int] = {k: 0 for k in SENSOR_KEYS}
        self._latched: dict[str, str] = {}
        self._recent: dict[str, deque] = {k: deque(maxlen=STUCK_SAMPLES) for k in SENSOR_KEYS}
        self._zhist: dict[str, deque] = {k: deque(maxlen=Z_WINDOW) for k in SENSOR_KEYS}
        self._worst: deque[tuple[int, float]] = deque(maxlen=TREND_WINDOW)
        self._prev_status: dict[str, str] = {}

    def reset(self) -> dict:
        self.rng = random.Random(self.seed)
        self._trip = None
        self._inject_severity = 1.0
        self._inject_onset_offset_h = 0.0
        episode = self.sim.episode + 1
        self.sim = _Sim(episode=episode)
        self._history.clear()
        self.truth.clear()
        self._last_telemetry = {}
        self._scheduled_repairs = []
        self._executed_repairs = []
        self._reset_estimators()
        self._current = self.step()
        return self._current

    def inject(
        self,
        name: str,
        *,
        severity: float = 1.0,
        onset_offset_h: float = 0.0,
        seed: Optional[int] = None,
    ) -> dict:
        catalog = load_scenario_catalog()
        if name not in catalog:
            raise KeyError(name)
        sev = float(severity)
        off_h = float(onset_offset_h)
        if not math.isfinite(sev) or not (0.0 <= sev <= 1.0):
            raise ValueError("severity must be a finite float in [0.0, 1.0]")
        if not math.isfinite(off_h):
            raise ValueError("onset_offset_h must be finite")
        if seed is not None:
            if int(seed) < 0:
                raise ValueError("seed must be >= 0")
            self.rng = random.Random(int(seed))
        self._inject_severity = sev
        self._inject_onset_offset_h = off_h
        held = self._last_telemetry.get("vibration_mm_s") if name == "sensor_stuck" else None
        self._trip = None
        self.sim = _Sim(tick=self.sim.tick, scenario=name, start=self.sim.tick, episode=self.sim.episode + 1, held=held)
        self._reset_estimators()  # a new episode starts with fresh estimator memory
        self._current = self.step()
        return self._current

    def current(self) -> dict:
        return self._current

    def current_v2(self) -> dict[str, Any]:
        """Minimal v2 projection for fallback SimulatedEngine without inventing absent fields."""
        s = self._current
        dx = s.get("diagnosis")
        diag_v2 = None
        if dx:
            diag_v2 = {
                "top3": [] if dx.get("sensor_fault") else [{
                    "mode": str(dx["failure_mode"]),
                    "component": dx.get("component"),
                    "probability": dx.get("confidence"),
                }],
                "verdict": "sensor" if dx.get("sensor_fault") else "asset",
                "causal_path": list(dx.get("causal_chain") or []),
                "faulty_sensors": [],
                "reasons": list(dx.get("evidence") or []),
            }
        rul_v1 = s.get("rul_hours") or {}
        return {
            "schema_version": "2.0",
            "asset_id": "centrifugal_pump_01",
            "tick": s["tick"],
            "scenario": s["scenario"],
            "status": s["status"],
            "status_reason": str(s.get("status_reason") or ("sensor fault" if (dx and dx.get("sensor_fault")) else s["status"])),
            "pump_state": s.get("pump_state", "running"),
            "trip": s.get("trip"),
            "twin_time": s.get("twin_time") or {"iso": s.get("twin_clock", ""), "hours": 0.0},
            "speed": s.get("speed", 1.0),
            "playing": s.get("playing", True),
            "cycle_ms": s.get("cycle_ms", 0.0),
            "context": {
                "load": round(float(s["telemetry"]["load_pct"]) / 100.0, 3) if s.get("telemetry", {}).get("load_pct") is not None else None,
                "ambient": s.get("telemetry", {}).get("ambient_temp_c"),
            },
            "components": [
                {
                    "id": c["id"],
                    "health": round(float(c["health"]) * 100.0, 1),
                    "index": round(1.0 - float(c["health"]), 4),
                    "z": float(s.get("anomaly_score", 0.0)),
                    "alert": c["status"] != "normal",
                    "data_quality": "ok",
                    "rul": {
                        "p10": rul_v1.get("p10"),
                        "p50": rul_v1.get("p50"),
                        "p90": rul_v1.get("p90"),
                        "reason": s.get("rul_reason"),
                    },
                }
                for c in s.get("components", [])
            ],
            "signals": [
                {
                    "id": k,
                    "measured": s["telemetry"].get(k),
                    "expected": s["expected"].get(k),
                    "residual": round(float(s["telemetry"][k]) - float(s["expected"][k]), 4)
                    if (s["telemetry"].get(k) is not None and s["expected"].get(k) is not None)
                    else None,
                    "z": None,
                    "quality": s["quality"].get(k, "missing"),
                }
                for k in SENSOR_KEYS
            ],
            "diagnosis": diag_v2,
            "risk_24h": {"p": None, "lo": None, "hi": None, "calibrated": False},
            "calibrated": False,
            "calibration": self.calibration_status(),
            "outside_calibrated_envelope": False,
            "envelope_warnings": [],
        }

    def history(self, n: int = 120) -> list[dict]:
        return list(self._history)[-n:]

    # ---- simulation (generates readings; has access to truth) ----------------------
    def _generate(self) -> tuple[dict, float, float, dict]:
        s, t = self.sim, self.sim.tick
        load = (92 + self.rng.uniform(-2, 2)) if s.scenario == "high_load_normal" else 60 + 8 * math.sin(t / 25) + self.rng.gauss(0, 1.5)
        load = _clamp(load, 5, 120)
        amb = (42.0 if s.scenario == "extreme_weather" else 28.0) + 4 * math.sin(t / 60)
        phys = _physics(load, amb)
        m: dict[str, Optional[float]] = {k: v * (1 + self.rng.gauss(0, NOISE_REL)) for k, v in phys.items()}
        catalog = load_scenario_catalog()
        spec = catalog.get(s.scenario, {})
        active_faults = [f for f in (spec.get("faults") or []) if f in FAULTS]
        if not active_faults and s.scenario in FAULTS:
            active_faults = [s.scenario]
        sev = getattr(self, "_inject_severity", 1.0)
        off_ticks = getattr(self, "_inject_onset_offset_h", 0.0) / HOURS_PER_TICK
        progress, fault = 0.0, (FAULTS[active_faults[0]] if active_faults else None)
        if fault:
            progress = _clamp(((t - s.start - off_ticks) / FAULT_TICKS), 0, 1) * sev
            for fname in active_faults:
                fspec = FAULTS[fname]
                for sensor, sign in fspec["sig"]:
                    m[sensor] += sign * LIMITS[sensor] * progress
                if fname == "bearing_wear":
                    c = cascade_strength(progress)
                    m["vibration_mm_s"] += 0.3 * LIMITS["vibration_mm_s"] * c
                    m["flow_m3h"] -= 0.5 * LIMITS["flow_m3h"] * c
                    m["discharge_pressure_bar"] -= 0.4 * LIMITS["discharge_pressure_bar"] * c
                    m["motor_current_a"] += 0.7 * LIMITS["motor_current_a"] * c
                if fname == "overheating":
                    c = cascade_strength(progress)
                    m["bearing_temp_c"] += 0.4 * LIMITS["bearing_temp_c"] * c
                    m["motor_current_a"] += 0.4 * LIMITS["motor_current_a"] * c
                if fname == "cavitation":
                    m["vibration_mm_s"] += self.rng.gauss(0, 0.3 * progress)
                    m["flow_m3h"] += self.rng.gauss(0, 2.0 * progress)
        elif s.scenario == "sensor_stuck":
            m["vibration_mm_s"] = s.held if s.held is not None else m["vibration_mm_s"]
        elif s.scenario == "sensor_dropout":
            m["bearing_temp_c"] = None
        elif s.scenario == "sensor_drift":
            m["bearing_temp_c"] += 0.2 * sev * (t - s.start)
        truth = {"progress": progress, "fault_active": bool(fault) and progress > 0}
        truth["rul"] = max(0.5, (1 - progress) * FAULT_TICKS * HOURS_PER_TICK) if fault else None
        return m, load, amb, truth

    def get_component_health(self, component: Optional[str] = None) -> float:
        cur = self._current or {}
        if component:
            for c in cur.get("components", []):
                if c.get("id") == component:
                    return float(c.get("health", cur.get("health_score", 1.0)))
        return float(cur.get("health_score", 1.0))

    def schedule_repair(
        self,
        component: str,
        action: str,
        delay_hours: float,
        work_order_id: int,
    ) -> dict[str, Any]:
        cur_h = (self.sim.tick - self.sim.start) * HOURS_PER_TICK
        exec_h = cur_h + max(0.0, float(delay_hours))
        before_h = self.get_component_health(component)
        item = {
            "work_order_id": int(work_order_id),
            "component": component,
            "action": action,
            "execute_at_h": exec_h,
            "before_health": before_h,
        }
        if delay_hours <= 0.0:
            repaired = self._apply_component_repair(item, advance_tick=False)
            after_h = float(repaired.get("health_score", 1.0))
            return {
                "executed_immediately": True,
                "scheduled_for_h": round(cur_h, 3),
                "before_health": before_h,
                "after_health": after_h,
                "tick": self.sim.tick,
                "twin_hour": round(cur_h, 3),
            }
        self._scheduled_repairs.append(item)
        return {
            "executed_immediately": False,
            "scheduled_for_h": round(exec_h, 3),
            "before_health": before_h,
            "after_health": None,
        }

    def drain_repair_executions(self) -> list[dict[str, Any]]:
        out = list(self._executed_repairs)
        self._executed_repairs.clear()
        return out

    def _apply_component_repair(self, item: dict[str, Any], *, advance_tick: bool = True) -> dict[str, Any]:
        before_h = self.get_component_health(item.get("component"))
        self.sim.scenario = "normal_operation"
        self.sim.held = None
        self._trip = None
        self._inject_severity = 1.0
        self._reset_estimators()
        measured, load, amb, _ = self._generate()
        if not advance_tick:
            self.sim.tick += 1
        state = self.process(measured, load, amb, speed_rpm=2900.0, scenario="normal_operation")
        after_h = float(state.get("health_score", 1.0))
        cur_h = (self.sim.tick - self.sim.start) * HOURS_PER_TICK
        ev = {
            "work_order_id": item["work_order_id"],
            "episode": self.sim.episode,
            "component": item.get("component"),
            "action": item.get("action"),
            "before_health": round(before_h, 4),
            "after_health": round(after_h, 4),
            "twin_hour": round(cur_h, 3),
            "tick": self.sim.tick,
        }
        state["repair_event"] = ev
        self._current = state
        if self._history:
            self._history[-1] = state
        self._executed_repairs.append(ev)
        return state

    def step(self) -> dict:
        self.sim.tick += 1
        cur_h = (self.sim.tick - self.sim.start) * HOURS_PER_TICK
        due = [r for r in self._scheduled_repairs if cur_h >= float(r["execute_at_h"])]
        if due:
            self._scheduled_repairs = [r for r in self._scheduled_repairs if cur_h < float(r["execute_at_h"])]
            return self._apply_component_repair(due[-1], advance_tick=False)
        if self._trip is not None:  # pump already tripped: nothing runs, temperatures decay
            self._current = stopped_state(self._current, tick=self.sim.tick, scenario=self.sim.scenario, trip=self._trip)
            self._history.append(self._current)
            return self._current
        measured, load, amb, truth = self._generate()
        state = self.process(measured, load, amb, speed_rpm=2900.0, scenario=self.sim.scenario)
        pred = state["rul_hours"]
        detected = (state["diagnosis"] is not None and not state["diagnosis"]["sensor_fault"]) or state["status"] != "normal"
        progress_seen = truth["progress"] >= 0.15
        has_rul = bool(fault := FAULTS.get(self.sim.scenario)) and pred.get("p50") is not None and truth["rul"] is not None
        self.truth.add(tick=state["tick"], episode=self.sim.episode, scenario=self.sim.scenario, truth_rul=truth["rul"], progress=truth["progress"],
                       fault_active=progress_seen, pred=pred, detected=detected, warned=state["status"] != "normal", has_rul=has_rul, risk=state["risk"])
        if should_trip(self.sim.scenario, truth["progress"], components=state["components"]):
            self._trip = trip_info(self.sim.scenario, self.sim.tick)
            state = stopped_state(state, tick=self.sim.tick, scenario=self.sim.scenario, trip=self._trip)
            if self._history:
                self._history[-1] = state
        return state

    def ingest(self, reading: dict[str, Any]) -> dict:
        """Score an externally supplied reading (replay client / real feed). No truth is available."""
        self.sim.tick += 1
        sensors = {k: reading.get(k) for k in SENSOR_KEYS}
        return self.process(sensors, float(reading["load_pct"]), float(reading.get("ambient_temp_c", 28.0)),
                            speed_rpm=float(reading.get("speed_rpm", 2900.0)), scenario="external_feed")

    # ---- estimation (measurements only) --------------------------------------------
    def process(self, measured: dict[str, Optional[float]], load: float, ambient: float, *, speed_rpm: float = 2900.0, scenario: str = "external_feed") -> dict:
        t0 = time.perf_counter()
        tick = self.sim.tick
        expected = self.baseline.predict(load, ambient)

        # 1. data quality
        quality: dict[str, str] = {}
        for k in SENSOR_KEYS:
            v = measured.get(k)
            if v is None:
                quality[k] = "dropout"
                continue
            buf = self._recent[k]
            buf.append(round(v, 9))
            quality[k] = "stuck" if len(buf) == STUCK_SAMPLES and max(buf) == min(buf) else "ok"
            if k in self._latched:
                quality[k] = self._latched[k]

        # 2. residuals vs load-conditioned expectation (signed z, in healthy-residual sigmas)
        zfull = {k: (measured[k] - expected[k]) / self.baseline.sigma[k] for k in SENSOR_KEYS if measured.get(k) is not None}
        for k, v in zfull.items():
            self._zhist[k].append(v)
        zmean = lambda k, n: (sum(list(self._zhist[k])[-n:]) / len(self._zhist[k])) if self._zhist[k] else 0.0

        def corroborated(k: str) -> bool:
            """Does a related sensor show a consistent shift in a failure-signature direction?"""
            for f in FAULTS.values():
                if any(s2 == k for s2, _ in f["sig"]):
                    for s2, sign2 in f["sig"]:
                        if s2 != k and len(self._zhist[s2]) >= 4 and sign2 * zmean(s2, Z_WINDOW) > CORROBORATE_Z:
                            return True
            return False

        # a latched drift is released if a related sensor later corroborates it (it was a real fault)
        for k in list(self._latched):
            if corroborated(k):
                del self._latched[k]
                self._dev_run[k] = 0
                quality[k] = "ok" if measured.get(k) is not None else "dropout"
        z = {k: v for k, v in zfull.items() if quality[k] == "ok"}
        for k in SENSOR_KEYS:
            self._dev_run[k] = self._dev_run[k] + 1 if (k in z and abs(z[k]) > Z_DEVIATION) else 0

        # 3. sensor drift: a lone sensor deviating for a long time with no corroborating sensor
        for k, run in self._dev_run.items():
            if run >= DRIFT_TICKS and k not in self._latched and not corroborated(k):
                self._latched[k] = quality[k] = "drift"
        z = {k: v for k, v in z.items() if quality[k] == "ok"}

        # 4. anomaly score (log scale of RMS residual, in sigmas)
        rms = math.sqrt(sum(v * v for v in z.values()) / len(z)) if z else 0.0
        anomaly = _clamp(math.log10(max(rms, 1.0)) / 2.0, 0.0, 1.0)

        # 5. fault severity against functional limits, smoothed
        raw, coverage = {}, {}
        for name, f in FAULTS.items():
            sens = [(s, sign) for s, sign in f["sig"] if s in z]
            if not sens:
                raw[name], coverage[name] = 0.0, 0.0
                continue
            sev_i = []
            for s, sign in sens:
                dev = sign * (measured[s] - expected[s])
                dead = DEADBAND_Z * self.baseline.sigma[s]
                sev_i.append(_clamp((dev - dead) / (LIMITS[s] - dead), 0.0, 1.0))
            raw[name] = sum(sev_i) / len(sev_i)
            coverage[name] = sum(1 for s_, sign_ in sens if sign_ * zmean(s_, 3) > SIG_Z) / len(sens)
        for name in FAULTS:
            self._sev[name] = EWMA_ALPHA * raw[name] + (1 - EWMA_ALPHA) * self._sev[name]
        worst_name = max(self._sev, key=self._sev.get)
        worst = self._sev[worst_name]
        self._worst.append((tick, max(raw.values())))

        # 6. risk, status, components
        base_risk = 0.01 + 0.02 * max(0.0, load - 80) / 20
        fault_risk = {f: self._sev[f] ** RISK_EXPONENT for f in FAULTS}
        risk = _clamp(1 - (1 - base_risk) * (1 - max(fault_risk.values())), 0, 1)
        warn, crit = self.thr["warning_risk"], self.thr["critical_risk"]
        rank = {"normal": 0, "warning": 1, "critical": 2}
        raw_status = lambda r: "critical" if r >= crit else "warning" if r >= warn else "normal"

        def status_of(r: float, key: str = "overall") -> str:
            """Status with hysteresis: stepping DOWN needs risk to clear the threshold by HYSTERESIS (no alert flapping)."""
            up, prev = raw_status(r), self._prev_status.get(key, "normal")
            out = up
            if rank[up] < rank[prev]:
                held = raw_status(r + HYSTERESIS)
                out = held if rank[held] <= rank[prev] else prev
            self._prev_status[key] = out
            return out

        components = []
        for cid, name in COMPONENTS:
            fname = COMP_TO_FAULT.get(cid)
            sev = self._sev[fname] if fname else 0.0
            r = sev ** RISK_EXPONENT
            components.append({"id": cid, "name": name, "health": round(BASE_HEALTH[cid] * (1 - sev), 3), "status": status_of(r, cid), "risk": round(r, 3)})
        health_score = min(c["health"] for c in components)  # series system: weakest link
        status = status_of(risk)

        # 7. diagnosis (best signature match), or a sensor fault
        diagnosis, best = None, None
        if worst >= 0.10:
            best = max(FAULTS, key=lambda f: (coverage[f], self._sev[f]))
            conf = _clamp(coverage[best] * (0.6 + 0.4 * min(1.0, self._sev[best] * 2)), 0, 0.97)
            if conf >= 0.45:
                ev = []
                for s, sign in FAULTS[best]["sig"]:
                    if s in z and abs(z[s]) > Z_DEVIATION and sign * z[s] > 0:
                        lab, unit = SENSOR_LABEL[s]
                        ev.append(f"{lab} {measured[s] - expected[s]:+.2f} {unit} vs expected ({z[s]:+.1f}σ)")
                root_comp = FAULTS[best]["component"]
                chain = [root_comp]
                for e in GRAPH["edges"]:
                    if e["from"] in chain and e["to"] not in chain:
                        chain.append(e["to"])
                diagnosis = {"component": root_comp, "failure_mode": best, "label": FAULTS[best]["label"], "confidence": round(conf, 2),
                             "sensor_fault": False, "evidence": ev or list(FAULTS[best]["signature"]), "causal_chain": chain}
        bad = {k: q for k, q in quality.items() if q != "ok"}
        if diagnosis is None and bad:
            k, q = next(iter(bad.items()))
            lab = SENSOR_LABEL[k][0]
            how = {"stuck": f"{lab} flat-lined for {STUCK_SAMPLES} samples while load varied", "dropout": f"{lab} reporting no data", "drift": f"{lab} deviates alone; no related sensor corroborates it"}[q]
            diagnosis = {"component": None, "failure_mode": f"sensor_{q}", "label": f"Sensor fault: {lab.lower()} sensor {q}", "confidence": 0.9, "sensor_fault": True, "evidence": [how]}

        # 8. alerts
        now_ms = int(time.time() * 1000)
        alerts = []
        if status != "normal" and diagnosis and not diagnosis["sensor_fault"]:
            alerts.append({"id": f"{best}-{status}", "level": status, "message": f"{diagnosis['label']} developing in {diagnosis['component']}", "ts": now_ms})
        for k, q in bad.items():
            lab = SENSOR_LABEL[k][0]
            msg = {"stuck": f"{lab} sensor appears stuck (sensor fault, not pump fault)", "dropout": f"{lab} sensor offline: no data (sensor fault, not pump fault)",
                   "drift": f"{lab} sensor appears to be drifting (sensor fault, not pump fault)"}[q]
            alerts.append({"id": f"sensor-{k}-{q}", "level": "warning", "message": msg, "ts": now_ms})

        # 9. remaining useful life with uncertainty (trend of severity)
        rul, rul_reason = self._rul(worst)

        twin_dt = datetime(2027, 1, 1, tzinfo=timezone.utc) + timedelta(hours=tick * HOURS_PER_TICK)
        twin_iso = twin_dt.isoformat()
        twin_h = round(max(0, tick - self.sim.start) * HOURS_PER_TICK, 4)
        state = {
            "ts": now_ms, "tick": tick, "twin_clock": twin_iso, "twin_time": {"iso": twin_iso, "hours": twin_h},
            "scenario": scenario, "status": status, "health_score": round(health_score, 3),
            "health_index": round(health_score, 3),
            "anomaly_score": round(anomaly, 3), "risk": round(risk, 3), "risk_24h": None, "rul_hours": rul,
            "rul_reason": rul_reason, "prior_rul": None,
            "telemetry": {**{k: (None if measured.get(k) is None else round(measured[k], 3)) for k in SENSOR_KEYS},
                          "speed_rpm": round(speed_rpm, 1), "ambient_temp_c": round(ambient, 1), "load_pct": round(load, 1)},
            "expected": {k: round(v, 3) for k, v in expected.items()}, "quality": quality, "components": components,
            "diagnosis": diagnosis, "alerts": alerts, "cycle_ms": 0.0, "playing": True, "speed": 1.0, "pump_state": "running", "trip": None,
            "calibrated": False,
            "calibration": self.calibration_status(),
            "outside_calibrated_envelope": False,
            "envelope_warnings": [],
        }
        state["cycle_ms"] = round((time.perf_counter() - t0) * 1000, 3)
        self._last_telemetry = {k: v for k, v in measured.items() if v is not None}
        self._history.append(state)
        self._current = state
        return state

    def _rul(self, sev_now: float) -> tuple[dict[str, Optional[float]], str]:
        slope, se, n = _trend(list(self._worst))
        if n >= 10 and slope > 1e-4 and slope > 2.0 * se:
            to_fail = lambda sl: max(0.5, (1.0 - sev_now) / sl * HOURS_PER_TICK)
            p50 = to_fail(slope)
            p10 = min(p50, to_fail(slope + 1.28 * se))
            p90 = max(p50, to_fail(max(slope - 1.28 * se, slope * 0.25)))
            half = max(0.15 * p50, 2 * HOURS_PER_TICK)
            p10 = max(0.5, min(p10, p50 - half))
            p90 = max(p90, p50 + half)
            return {"p10": round(p10, 1), "p50": round(p50, 1), "p90": round(max(p90, p50), 1)}, "degrading"
        reason = "healthy" if sev_now < 0.10 else "no_trend"
        return {"p10": None, "p50": None, "p90": None}, reason

    # ---- decisions & analysis ------------------------------------------------------
    def recommendation(self) -> dict:
        from twinforge.decide import DEFAULT_SAFETY_MARGIN_H, optimize_maintenance_timing, resolve_action_and_deadline  # type: ignore

        s = self._current
        if s.get("pump_state") == "tripped" and s.get("trip"):
            return tripped_recommendation(s, self.costs["failure_usd"])
        dx = s["diagnosis"]
        comp = dx["component"] if dx and not dx["sensor_fault"] else None
        c = self.costs
        is_sensor_fault = bool(dx and dx["sensor_fault"] and s["status"] == "normal")
        sensor = dx["label"].split("Sensor fault: ")[-1] if is_sensor_fault else None
        if is_sensor_fault:
            resolved = resolve_action_and_deadline(
                component_status="sensor_fault",
                rul_low_h=None,
                failure_risk=0.0,
                optimal_repair_at_h=None,
                component=comp or "pump",
                safety_margin_h=float(c.get("safety_margin_h", DEFAULT_SAFETY_MARGIN_H)),
                warning_risk=self.thr["warning_risk"],
                critical_risk=self.thr["critical_risk"],
                sensor_fault=True,
                sensor_label=sensor,
            )
            return {
                "action": resolved["action"],
                "urgency": resolved["urgency"],
                "component": None,
                "confidence": dx["confidence"],
                "explanation": [f"Diagnosis: {dx['label']}", *dx["evidence"], "Pump health estimate excludes this sensor until it is repaired."],
                "cost_if_ignored_usd": 0,
                "act_by_hours": resolved["deadline_hours"],
            }
        target = comp or "pump"
        rul_p10 = s["rul_hours"].get("p10")
        rul_p50 = s["rul_hours"].get("p50")
        rul_p90 = s["rul_hours"].get("p90")
        opt_h: Optional[int] = None
        if rul_p50 is not None:
            opt = optimize_maintenance_timing(
                current_index=max(0.0, 1.0 - float(s.get("health_score", 1.0))),
                rate_per_h=None,
                maintenance_cfg={
                    "repair_cost": float(c.get("planned_maintenance_usd", 4200)),
                    "failure_cost": float(c.get("failure_usd", 18000)),
                    "lead_time_h": 12.0,
                },
                horizon_h=72,
                downtime_planned_h=float(c.get("planned_downtime_hours", 6.0)),
                downtime_failure_h=float(c.get("failure_downtime_hours", 48.0)),
                rul_h=rul_p50,
                rul_low_h=rul_p10,
                rul_high_h=rul_p90,
                risk_in_horizon=s.get("risk"),
                rul_reason=s.get("rul_reason"),
            )
            if opt.get("optimal_repair_at_h") is not None:
                opt_h = int(opt["optimal_repair_at_h"])

        resolved = resolve_action_and_deadline(
            component_status=s["status"],
            rul_low_h=rul_p10,
            failure_risk=s.get("risk"),
            optimal_repair_at_h=opt_h,
            component=target,
            safety_margin_h=float(c.get("safety_margin_h", DEFAULT_SAFETY_MARGIN_H)),
            warning_risk=self.thr["warning_risk"],
            critical_risk=self.thr["critical_risk"],
        )
        rul_line = (
            f"Estimated RUL {rul_p50} h (P10 {rul_p10}, P90 {rul_p90})"
            if rul_p50 is not None
            else f"RUL unavailable ({s.get('rul_reason') or 'no_trend'}: no valid degradation trend)"
        )
        expl = [f"Diagnosis: {dx['label']}", *dx["evidence"], rul_line,
                f"Failure risk {s['risk']:.0%}"] if dx and s["status"] != "normal" else ["All signals within load-conditioned expectation."]
        return {
            "action": resolved["action"],
            "urgency": resolved["urgency"],
            "component": comp,
            "confidence": dx["confidence"] if dx else 0.9,
            "explanation": expl,
            "cost_if_ignored_usd": int(round(s["risk"] * c["failure_usd"])) if resolved["urgency"] != "normal" else 0,
            "optimal_repair_at_h": opt_h if rul_p10 is not None else None,
            "act_by_hours": resolved["deadline_hours"],
        }

    def _expected_cost(self, risk: float) -> tuple[float, float]:
        c = self.costs
        return ((1 - risk) * c["planned_downtime_hours"] + risk * c["failure_downtime_hours"],
                (1 - risk) * c["planned_maintenance_usd"] + risk * c["failure_usd"])

    def whatif(
        self,
        load_delta_pct: float = 0,
        ambient_delta_c: float = 0,
        delay_maintenance_days: float = 0,
        component: str = "bearings",
        extra_damage_pct: float = 0,
        sensor_fault: str = "none",
        repair_at_h: Optional[float] = None,
    ) -> dict:
        t0 = time.perf_counter()
        s = self._current
        rul0_raw = s["rul_hours"].get("p50")
        rul_p10 = s["rul_hours"].get("p10")
        rul_p90 = s["rul_hours"].get("p90")
        comp_map = {"bearings": "bearing", "impeller": "impeller", "motor": "motor", "seal": "seal", "casing": "casing"}
        aiml_comp = comp_map.get(component, "bearing")
        try:
            from twinforge.profile import load_profile  # type: ignore
            from twinforge.whatif import simulate_counterfactual  # type: ignore

            prof = load_profile()
            snap = {
                "load": round(float((s.get("telemetry") or {}).get("rpm", 1450.0)) / 1450.0 * 0.75, 3),
                "ambient": float((s.get("telemetry") or {}).get("ambient_temp", 30.0)),
                "components": {
                    aiml_comp: {
                        "index": max(0.0, 1.0 - float(s.get("health_score", 1.0))),
                        "health": round(100.0 * float(s.get("health_score", 1.0)), 1),
                    }
                },
            }
            sim = simulate_counterfactual(
                snapshot=snap,
                component=aiml_comp,
                rate_per_h=0.0 if rul0_raw is None else max(1e-4, (1.0 - snap["components"][aiml_comp]["index"]) / max(1.0, float(rul0_raw))),
                baseline=None,
                profile=prof,
                load_delta_pct=float(load_delta_pct),
                ambient_delta_c=float(ambient_delta_c),
                delay_maintenance_days=float(delay_maintenance_days),
                extra_damage_pct=float(extra_damage_pct),
                sensor_fault=str(sensor_fault),
                repair_at_h=repair_at_h,
                rul_h=float(rul0_raw) if rul0_raw is not None else None,
                rul_low_h=float(rul_p10) if rul_p10 is not None else None,
                rul_high_h=float(rul_p90) if rul_p90 is not None else None,
                risk0=float(s["risk"]),
                rul_reason_hint=str(s.get("rul_reason") or "no_trend"),
                costs=self.costs,
                thresholds=self.thr,
                display_component=(s["diagnosis"] or {}).get("component") or component or "pump",
            )
            return {
                "inputs": {
                    "load_delta_pct": load_delta_pct,
                    "ambient_delta_c": ambient_delta_c,
                    "delay_maintenance_days": delay_maintenance_days,
                    "component": component,
                    "extra_damage_pct": extra_damage_pct,
                    "sensor_fault": sensor_fault,
                    "repair_at_h": repair_at_h,
                },
                "baseline": sim["baseline"],
                "result": sim["result"],
                "rul_reason": sim["rul_reason"],
                "downtime_avoided_h": sim["downtime_avoided_h"],
                "net_savings_usd": sim["net_savings_usd"],
                "recommendation": sim["recommendation"],
                "act_by_hours": sim.get("act_by_hours"),
                "factors": sim["factors"],
                "trajectory": sim["trajectory"],
                "sensitivity_band": sim["sensitivity_band"],
                "optimizer_curve": sim["optimizer_curve"],
                "extrapolating": sim["extrapolating"],
                "assumptions": sim["assumptions"],
                "compute_ms": round((time.perf_counter() - t0) * 1000, 3),
            }
        except Exception:
            pass
        rul0: Optional[float] = float(rul0_raw) if rul0_raw is not None else None
        risk0 = float(s["risk"])

        def outcome(load_d, amb_d, delay_d, dmg_pct=0.0, s_fault="none", rep_h=None) -> tuple[Optional[float], float]:
            mult = max(0.25, 1 + 0.012 * load_d + 0.008 * amb_d)        # wear acceleration
            dmg_factor = max(0.2, 1.0 - float(dmg_pct) / 100.0)
            sensor_pen = 0.08 if s_fault != "none" else 0.0
            if rul0 is not None:
                rul_eff = max(1.0, (rul0 * dmg_factor) / mult - delay_d * 24)
                risk = _clamp(1 - (1 - risk0) ** (rul0 / rul_eff) + sensor_pen, 0, 1)
                if rep_h is not None and rep_h < rul_eff:
                    risk = _clamp(min(risk, 0.08 + 0.02 * (rep_h / max(rul_eff, 1.0))), 0, 1)
                    return None, risk
                return rul_eff, risk
            stress_mult = (mult * (1 + 0.02 * delay_d)) / dmg_factor
            base_r = _clamp(1 - (1 - max(risk0, 0.01 if (stress_mult > 1.0 or dmg_pct > 0) else risk0)) ** stress_mult + 0.15 * (float(dmg_pct) / 100.0) + sensor_pen, 0, 1)
            if load_d == 0 and amb_d == 0 and delay_d == 0 and dmg_pct == 0 and s_fault == "none":
                base_r = risk0
            if rep_h is not None:
                base_r = _clamp(min(base_r, 0.08), 0, 1)
            return None, base_r

        rul1, risk1 = outcome(load_delta_pct, ambient_delta_c, delay_maintenance_days, extra_damage_pct, sensor_fault, repair_at_h)

        def pack(rul: Optional[float], risk: float):
            dt, cost = self._expected_cost(risk)
            return {"rul_hours": round(rul, 1) if rul is not None else None, "risk": round(risk, 3), "downtime_hours": round(dt, 1), "cost_usd": int(round(cost))}

        factors = [
            {"name": "Operating load", "weight": round(outcome(load_delta_pct, 0, 0)[1] - risk0, 3)},
            {"name": "Ambient temperature", "weight": round(outcome(0, ambient_delta_c, 0)[1] - risk0, 3)},
            {"name": "Maintenance delay", "weight": round(outcome(0, 0, delay_maintenance_days)[1] - risk0, 3)},
        ]
        if extra_damage_pct > 0:
            factors.append({"name": f"{component} degradation (+{extra_damage_pct:.0f}%)", "weight": round(outcome(0, 0, 0, extra_damage_pct)[1] - risk0, 3)})
        if sensor_fault != "none":
            factors.append({"name": f"Sensor disruption ({sensor_fault})", "weight": round(outcome(0, 0, 0, 0, sensor_fault)[1] - risk0, 3)})
        if repair_at_h is not None:
            factors.append({"name": f"Planned repair (@ {repair_at_h:.0f}h)", "weight": round(outcome(load_delta_pct, ambient_delta_c, delay_maintenance_days, extra_damage_pct, sensor_fault, repair_at_h)[1] - outcome(load_delta_pct, ambient_delta_c, delay_maintenance_days, extra_damage_pct, sensor_fault, None)[1], 3)})

        traj = []
        base_scale = max(rul0, 1.0) if rul0 is not None else 360.0
        res_scale = max(rul1, 1.0) if rul1 is not None else 360.0
        for d in range(15):
            b_r = round(_clamp(1 - (1 - risk0) ** (1 + d * 24 / base_scale), 0, 1), 3)
            if repair_at_h is not None and d * 24 >= repair_at_h:
                s_r = round(_clamp(0.05 + 0.01 * max(0.0, d - repair_at_h / 24.0), 0, 1), 3)
            else:
                s_r = round(_clamp(1 - (1 - risk1) ** (1 + d * 24 / res_scale), 0, 1), 3)
            traj.append({"day": d, "baseline_risk": b_r, "scenario_risk": s_r})
        comp = (s["diagnosis"] or {}).get("component") or component or "pump"
        crit, warn = self.thr["critical_risk"], self.thr["warning_risk"]
        from twinforge.decide import DEFAULT_SAFETY_MARGIN_H, resolve_action_and_deadline  # type: ignore

        cf_status = "critical" if risk1 >= crit else ("warning" if risk1 >= warn else "normal")
        resolved_cf = resolve_action_and_deadline(
            component_status=cf_status,
            rul_low_h=rul1 * 0.8 if rul1 is not None else None,
            failure_risk=risk1,
            optimal_repair_at_h=repair_at_h,
            component=comp,
            safety_margin_h=float(self.costs.get("safety_margin_h", DEFAULT_SAFETY_MARGIN_H)),
            warning_risk=warn,
            critical_risk=crit,
            sensor_fault=(sensor_fault != "none" and risk1 < crit),
            sensor_label=f"{sensor_fault} channel on {comp}" if sensor_fault != "none" else None,
        )
        rec = resolved_cf["action"]
        act_by_h_cf = resolved_cf["deadline_hours"]
        res_packed = pack(rul1, risk1)
        dt_avoided = round(max(0.0, self.costs["failure_downtime_hours"] - res_packed["downtime_hours"]), 1)
        net_savings = int(round(max(0.0, self.costs["failure_usd"] - res_packed["cost_usd"])))
        extrap = abs(float(load_delta_pct)) > 35.0 or abs(float(ambient_delta_c)) > 20.0
        rul_reason = "degrading" if rul1 is not None else ("healthy" if repair_at_h is not None else str(s.get("rul_reason") or "no_trend"))
        return {
            "inputs": {
                "load_delta_pct": load_delta_pct,
                "ambient_delta_c": ambient_delta_c,
                "delay_maintenance_days": delay_maintenance_days,
                "component": component,
                "extra_damage_pct": extra_damage_pct,
                "sensor_fault": sensor_fault,
                "repair_at_h": repair_at_h,
            },
            "baseline": pack(rul0, risk0),
            "result": res_packed,
            "rul_reason": rul_reason,
            "downtime_avoided_h": dt_avoided,
            "net_savings_usd": net_savings,
            "recommendation": rec,
            "act_by_hours": act_by_h_cf,
            "factors": factors,
            "trajectory": traj,
            "extrapolating": extrap,
            "assumptions": [
                "Wear rate scales with operating load and ambient thermal stress.",
                "Planned intervention resets accumulated risk toward healthy baseline.",
            ],
            "compute_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    def forecast(self, n: int = 120) -> dict:
        h = self.history(n)
        return {"rul_hours": self._current["rul_hours"], "rul_reason": self._current.get("rul_reason"), "prior_rul": self._current.get("prior_rul"), "risk": self._current["risk"],
                "series": [{"tick": x["tick"], "risk": x["risk"], "rul_p50": x["rul_hours"]["p50"], "rul_p10": x["rul_hours"]["p10"], "rul_p90": x["rul_hours"]["p90"], "rul_reason": x.get("rul_reason")} for x in h]}

    def graph(self) -> dict:
        return GRAPH

    def failure_modes(self, include_extended: bool = False) -> dict:
        return {k: {"label": v["label"], "component": v["component"], "signature": v["signature"], "extended": False} for k, v in FAULTS.items()}

    # ---- evaluation (reads TruthLog) -------------------------------------------------
    def rul_vs_truth(self, n: int = 300) -> dict:
        rows = list(self.truth.rows)[-n:]
        scored = [r for r in rows if r.get("has_rul", True) and r.get("p50") is not None and r.get("truth_rul") is not None]
        view_rows = scored if scored else rows
        series = [{"tick": r["tick"], "scenario": r["scenario"], "truth_rul": round(r["truth_rul"], 1) if r["truth_rul"] is not None else None, "predicted_p50": r["p50"], "predicted_p10": r["p10"], "predicted_p90": r["p90"]} for r in view_rows]
        if not scored:
            return {"series": series, "summary": {"mae_h": None, "coverage": None, "n": 0}, "note": NOTE_TRUTH}
        mae = sum(abs(r["p50"] - r["truth_rul"]) for r in scored) / len(scored)
        cov = sum(1 for r in scored if r["p10"] <= r["truth_rul"] <= r["p90"]) / len(scored)
        return {"series": series, "summary": {"mae_h": round(mae, 1), "coverage": round(cov, 3), "n": len(scored)}, "note": NOTE_TRUTH}

    def metrics(self) -> dict:
        rows = list(self.truth.rows)
        out: dict[str, Any] = {"samples": len(rows), "precision": None, "recall": None, "f1": None, "false_alarm_rate": None,
                               "detection_latency_s": None, "rul_mae_h": None, "warning_lead_time_h": None}
        if not rows:
            return out
        tp = sum(1 for r in rows if r["fault_active"] and r["detected"])
        fp = sum(1 for r in rows if not r["fault_active"] and r["detected"])
        fn = sum(1 for r in rows if r["fault_active"] and not r["detected"])
        tn = sum(1 for r in rows if not r["fault_active"] and not r["detected"])
        if tp + fp:
            out["precision"] = round(tp / (tp + fp), 3)
        if tp + fn:
            out["recall"] = round(tp / (tp + fn), 3)
        if out["precision"] is not None and out["recall"] is not None and (out["precision"] + out["recall"]):
            out["f1"] = round(2 * out["precision"] * out["recall"] / (out["precision"] + out["recall"]), 3)
        if fp + tn:
            out["false_alarm_rate"] = round(fp / (fp + tn), 3)
        out["rul_mae_h"] = self.rul_vs_truth(len(rows))["summary"]["mae_h"]
        lat, lead = [], []
        for ep in self.truth.episodes.values():
            if ep["first_detect"] is not None:
                lat.append((ep["first_detect"] - ep["start"]) * SAMPLE_SECONDS)
            if ep["first_warn"] is not None:
                lead.append((ep["start"] + FAULT_TICKS - ep["first_warn"]) * HOURS_PER_TICK)
        if lat:
            out["detection_latency_s"] = round(sum(lat) / len(lat), 1)
        if lead:
            out["warning_lead_time_h"] = round(sum(lead) / len(lead), 1)
        return out


NOTE_TRUTH = "Ground truth is used for evaluation only, never fed to the predictor."
