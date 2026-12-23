"""Adapter bridging Backend EngineProtocol to the real AI/ML `src/twinforge` Engine."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import random
import time
from typing import Any, Optional

import numpy as np
import pandas as pd
import sklearn

from ..schemas.telemetry import SENSOR_KEYS
from .agent_service import AgentService, ensure_aiml_src_on_path
from .pump_trip import (
    CASCADE_EFFECTS,
    cascade_strength,
    mark_running,
    should_trip,
    stopped_state,
    trip_info,
    tripped_recommendation,
)
from .simulated_engine import (
    FAULTS,
    FAULT_TICKS,
    GRAPH,
    HOURS_PER_TICK,
    NOMINAL_LIFE_H,
    NOTE_TRUTH,
    SAMPLE_SECONDS,
    SCENARIOS,
    SENSOR_SCENARIOS,
    TruthLog,
)

# Map Backend 6-sensor keys <-> AI/ML 9-signal pump keys.
_SENSOR_TO_AIML = {
    "vibration_mm_s": "vibration",
    "bearing_temp_c": "bearing_temp",
    "motor_current_a": "motor_current",
    "discharge_pressure_bar": "discharge_pressure",
    "suction_pressure_bar": "suction_pressure",
    "flow_m3h": "flow_rate",
}
_AIML_TO_SENSOR = {v: k for k, v in _SENSOR_TO_AIML.items()}
_EXTRA_SENSOR_TO_AIML = {
    "motor_temp_c": "motor_temp",
    "seal_leakage_ml_min": "seal_leakage",
}

EXTENDED_FAULTS: dict[str, dict[str, Any]] = {
    "suction_blockage": {
        "component": "impeller",
        "label": "Suction blockage",
        "signature": ["suction_pressure_bar drops", "flow_m3h drops", "motor_current_a drops"],
    },
    "shaft_misalignment": {
        "component": "bearings",
        "label": "Shaft misalignment",
        "signature": ["vibration_mm_s rises", "bearing_temp_c rises", "motor_current_a rises slightly"],
    },
    "coupling_looseness": {
        "component": "bearings",
        "label": "Coupling looseness",
        "signature": ["vibration_mm_s erratic", "flow_m3h fluctuates"],
    },
    "volute_erosion": {
        "component": "casing",
        "label": "Volute erosion",
        "signature": ["discharge_pressure_bar drops", "flow_m3h drops", "vibration_mm_s rises"],
    },
    "wear_ring_clearance": {
        "component": "casing",
        "label": "Wear ring clearance",
        "signature": ["flow_m3h drops", "discharge_pressure_bar sags", "motor_current_a rises"],
    },
}
ALL_FAULTS: dict[str, dict[str, Any]] = {**FAULTS, **EXTENDED_FAULTS}
EXTENDED_SCENARIOS: list[str] = [*SCENARIOS, *EXTENDED_FAULTS.keys()]

# Group AI/ML 9 centrifugal pump components into the 5 Backend/Frontend display subsystems.
_COMP_GROUPS: dict[str, tuple[str, ...]] = {
    "motor": ("motor",),
    "bearings": ("bearing", "coupling", "shaft"),
    "impeller": ("impeller", "suction_line"),
    "seal": ("mechanical_seal",),
    "casing": ("volute_casing", "wear_rings"),
}
_AIML_TO_BACKEND_COMP = {
    aiml_c: back_c for back_c, group in _COMP_GROUPS.items() for aiml_c in group
}
_BACKEND_COMP_META = [
    ("motor", "Motor"),
    ("bearings", "Bearings"),
    ("impeller", "Impeller"),
    ("seal", "Mechanical seal"),
    ("casing", "Casing / volute"),
]
_QUALITY_MAP = {
    "ok": "ok",
    "stuck": "stuck",
    "missing": "dropout",
    "out_of_range": "dropout",
    "drift": "drift",
}


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _sha256_file(path: Path) -> Optional[str]:
    if not path.is_file():
        return None
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except Exception:
        return None


def inspect_model_artifacts(models_dir: Path, tag: str = "local") -> list[dict[str, Any]]:
    """Inspect required AI/ML model files on disk (used by fallback/health reporting)."""
    specs = (
        ("baseline_ridge", "baseline_ridge.joblib", f"RidgeCV@{tag}"),
        ("fault_classifier", "fault_classifier.joblib", f"HistGB-9m@{tag}"),
        ("rul_forecaster", "rul_forecaster.joblib", f"CQR-P25@{tag}"),
    )
    return [
        {
            "name": name,
            "loaded": False,
            "version": ver if (models_dir / fname).is_file() else None,
            "sha256": _sha256_file(models_dir / fname),
        }
        for name, fname, ver in specs
    ]


class TwinForgeAdapter:
    """EngineProtocol adapter powered by `twinforge.Engine`, `PumpFaultClassifier`, `RULForecaster`, and `AgentService`."""

    def __init__(
        self,
        seed: int = 42,
        history_size: int = 600,
        costs: Optional[dict[str, Any]] = None,
        thresholds: Optional[dict[str, Any]] = None,
        models_dir: Optional[str | Path] = None,
    ) -> None:
        ensure_aiml_src_on_path()
        from twinforge import Engine as AiMlEngine  # type: ignore
        from twinforge.decide import optimize_maintenance_timing  # type: ignore
        from twinforge.profile import load_profile  # type: ignore
        from twinforge.simulate.faults import apply_pump_fault_effects  # type: ignore
        from twinforge.simulate.pump_model import simulate_healthy_pump_signals  # type: ignore
        from twinforge.state.baseline import Baseline  # type: ignore

        self._apply_fault = apply_pump_fault_effects
        self._pump_steady = simulate_healthy_pump_signals
        self._optimize_timing = optimize_maintenance_timing
        self._baseline_cls = Baseline

        self.seed = int(seed)
        self.costs = costs or {
            "planned_maintenance_usd": 4200,
            "planned_downtime_hours": 6,
            "failure_usd": 18000,
            "failure_downtime_hours": 48,
        }
        self.thr = thresholds or {"warning_risk": 0.30, "critical_risk": 0.70}
        self.profile = load_profile()
        # Use responsive streaming persistence while preserving multivariate + CQR AI/ML models.
        self.profile["anomaly"]["smooth"] = min(int(self.profile["anomaly"].get("smooth", 15)), 6)
        self.profile["anomaly"]["persist"] = min(int(self.profile["anomaly"].get("persist", 10)), 4)

        self.aiml = AiMlEngine(profile=self.profile, db=":memory:", models_dir=models_dir)
        self.agent_service = AgentService()
        self.truth = TruthLog()
        self._history: deque[dict[str, Any]] = deque(maxlen=history_size)

        self._model_tag = self._read_model_tag(self.aiml.models_dir)
        self._risk_cal = self._read_calibration_method(self.aiml.models_dir)
        self._baseline_file_loaded = False
        self._model_health: dict[str, Any] = self.verify_models_and_selftest()
        self._baseline_file_loaded = any(
            m["name"] == "baseline_ridge" and m["loaded"] for m in self._model_health["models"]
        )

        self._episode = 0
        self._tick = 0
        self._trip: dict[str, Any] | None = None
        self._scenario = "normal_operation"
        self._start_tick = 0
        self._held_stuck: float | None = None
        self._last_telemetry: dict[str, float] = {}
        self._ts_cursor = datetime(2027, 1, 1, tzinfo=timezone.utc)
        self._rng = random.Random(self.seed)
        self._np_rng = np.random.default_rng(self.seed)
        self.reset()

    @staticmethod
    def _read_model_tag(models_dir: Path) -> str:
        for fname, key in (("baseline_meta.json", "trained_at_utc"), ("training_report.json", "generated_at_utc")):
            p = Path(models_dir) / fname
            if p.is_file():
                try:
                    raw = json.loads(p.read_text(encoding="utf-8")).get(key, "")
                    if isinstance(raw, str) and len(raw) >= 10:
                        return raw[:10]
                except Exception:
                    pass
        return "local"

    @staticmethod
    def _read_calibration_method(models_dir: Path) -> str:
        p = Path(models_dir) / "forecast_params.json"
        if p.is_file():
            try:
                val = json.loads(p.read_text(encoding="utf-8")).get("predict", {}).get("risk_calibration")
                if val:
                    return str(val)
            except Exception:
                pass
        return "isotonic"

    def verify_models_and_selftest(self) -> dict[str, Any]:
        """Verify required model files exist, load cleanly, and pass sample prediction checks."""
        models_dir = Path(self.aiml.models_dir)
        tag = self._model_tag
        errors: list[str] = []
        models_out: list[dict[str, Any]] = []

        # 1. Baseline RidgeCV check + known healthy prediction
        b_path = models_dir / "baseline_ridge.joblib"
        b_sha = _sha256_file(b_path)
        b_loaded = False
        b_ver = f"RidgeCV@{tag}" if b_path.is_file() else None
        if not b_path.is_file():
            errors.append(f"baseline_ridge missing: {b_path}")
        else:
            try:
                loaded_b = self._baseline_cls.load(models_dir)
                sample_df = pd.DataFrame([{"load": 0.7, "ambient_temp": 28.0}])
                exp = loaded_b.expected(sample_df)
                if exp.shape[0] != 1 or exp.shape[1] < 6:
                    raise ValueError(f"unexpected baseline output shape {exp.shape}")
                vals = exp.iloc[0].to_dict()
                for k, v in vals.items():
                    if not math.isfinite(float(v)):
                        raise ValueError(f"non-finite baseline prediction for {k}")
                if not (0.0 <= float(vals.get("vibration", 0.0)) <= 60.0 and 0.0 <= float(vals.get("flow_rate", 0.0)) <= 1000.0):
                    raise ValueError("baseline prediction out of physical pump range")
                b_loaded = True
            except Exception as exc:
                errors.append(f"baseline_ridge failed self-test ({b_path}): {exc}")
        models_out.append({"name": "baseline_ridge", "loaded": b_loaded, "version": b_ver, "sha256": b_sha})

        # 2. Fault Classifier check + sample prediction
        c_path = models_dir / "fault_classifier.joblib"
        c_sha = _sha256_file(c_path)
        c_loaded = False
        c_ver = f"HistGB-9m@{tag}" if c_path.is_file() else None
        clf = getattr(self.aiml, "fault_classifier", None)
        if not c_path.is_file():
            errors.append(f"fault_classifier missing: {c_path}")
        elif clf is None or not getattr(clf, "is_fitted", False):
            errors.append(f"fault_classifier failed to load cleanly from {c_path}")
        else:
            try:
                sample_z = {s: 0.0 for s in ("vibration", "bearing_temp", "motor_temp", "suction_pressure", "discharge_pressure", "flow_rate", "motor_current")}
                probs = clf.predict_proba_dict(sample_z)
                if not probs:
                    raise ValueError("classifier returned empty class probabilities")
                total_p = sum(float(v) for v in probs.values())
                if not (0.95 <= total_p <= 1.05) or any(not (0.0 <= float(v) <= 1.0) for v in probs.values()):
                    raise ValueError(f"invalid classifier probability distribution sum={total_p}")
                c_loaded = True
            except Exception as exc:
                errors.append(f"fault_classifier failed self-test ({c_path}): {exc}")
        models_out.append({"name": "fault_classifier", "loaded": c_loaded, "version": c_ver, "sha256": c_sha})

        # 3. CQR RUL Forecaster check + sample prediction
        r_path = models_dir / "rul_forecaster.joblib"
        r_sha = _sha256_file(r_path)
        r_loaded = False
        fc = getattr(self.aiml, "rul_forecaster", None)
        cal_method = getattr(getattr(fc, "risk_calibrator", None), "method", self._risk_cal) if fc is not None else self._risk_cal
        r_ver = f"CQR-P25-{cal_method}@{tag}" if r_path.is_file() else None
        if not r_path.is_file():
            errors.append(f"rul_forecaster missing: {r_path}")
        elif fc is None or not getattr(fc, "is_fitted", False):
            errors.append(f"rul_forecaster failed to load cleanly from {r_path}")
        else:
            try:
                pred = fc.predict(np.linspace(0.18, 0.45, 90), sample_seconds=60.0, component="bearing")
                for key in ("rul_h", "rul_low_h", "rul_high_h", "risk_in_horizon"):
                    if key not in pred or not math.isfinite(float(pred[key])):
                        raise ValueError(f"invalid forecaster output key {key}")
                if not (0.0 <= pred["rul_low_h"] <= pred["rul_h"] <= pred["rul_high_h"]):
                    raise ValueError("forecaster RUL quantiles unordered")
                if not (0.0 <= pred["risk_in_horizon"] <= 1.0):
                    raise ValueError("forecaster risk out of [0, 1]")
                r_loaded = True
            except Exception as exc:
                errors.append(f"rul_forecaster failed self-test ({r_path}): {exc}")
        models_out.append({"name": "rul_forecaster", "loaded": r_loaded, "version": r_ver, "sha256": r_sha})

        return {
            "ok": all(m["loaded"] for m in models_out) and len(errors) == 0,
            "errors": errors,
            "models": models_out,
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
        }

    def engine_info(self) -> dict[str, Any]:
        fc = getattr(self.aiml, "rul_forecaster", None)
        clf = getattr(self.aiml, "fault_classifier", None)
        forecaster_loaded = bool(fc is not None and getattr(fc, "is_fitted", False))
        classifier_loaded = bool(clf is not None and getattr(clf, "is_fitted", False))
        is_fallback = not (self._baseline_file_loaded and forecaster_loaded and classifier_loaded)
        tag = self._model_tag
        cal_method = getattr(getattr(fc, "risk_calibrator", None), "method", self._risk_cal) if forecaster_loaded else "fallback"
        return {
            "engine_mode": "fallback" if is_fallback else "twinforge",
            "is_fallback": is_fallback,
            "forecaster_loaded": forecaster_loaded,
            "model_versions": {
                "baseline": f"RidgeCV@{tag}" if self._baseline_file_loaded else "RidgeCV-inline",
                "classifier": f"HistGB-9m@{tag}" if classifier_loaded else "heuristic-fallback",
                "forecaster": f"CQR-P25-{cal_method}@{tag}" if forecaster_loaded else "theilsen-fallback",
            },
            "twin_clock": self._ts_cursor.isoformat(),
        }

    @property
    def episode(self) -> int:
        return self._episode

    def scenarios(self, include_extended: bool = False) -> list[str]:
        return list(EXTENDED_SCENARIOS) if include_extended else list(SCENARIOS)

    def current(self) -> dict[str, Any]:
        return self._current

    def history(self, n: int = 120) -> list[dict[str, Any]]:
        return list(self._history)[-n:]

    def graph(self) -> dict[str, Any]:
        return GRAPH

    def failure_modes(self, include_extended: bool = False) -> dict[str, Any]:
        source = ALL_FAULTS if include_extended else FAULTS
        return {
            k: {
                "label": v["label"],
                "component": v["component"],
                "signature": v["signature"],
                "extended": k in EXTENDED_FAULTS,
            }
            for k, v in source.items()
        }

    def reset(self) -> dict[str, Any]:
        self._episode += 1
        self._tick = 0
        self._scenario = "normal_operation"
        self._start_tick = 0
        self._trip = None
        self._held_stuck = None
        self._last_telemetry = {}
        self._history.clear()
        self.truth.clear()
        self._ts_cursor = datetime(2027, 1, 1, tzinfo=timezone.utc)
        self._rng = random.Random(self.seed)
        self._np_rng = np.random.default_rng(self.seed)
        self.aiml.reset()

        # Pre-seed a brief healthy buffer so rolling medians & Ridge residuals initialize cleanly.
        for _ in range(8):
            self._tick += 1
            self._current = self._run_sim_step(record_truth=False)
        return self._current

    def inject(self, name: str) -> dict[str, Any]:
        if name not in EXTENDED_SCENARIOS:
            raise KeyError(name)
        self._episode += 1
        self._scenario = name
        self._start_tick = self._tick
        self._trip = None
        self._held_stuck = self._last_telemetry.get("vibration_mm_s") if name == "sensor_stuck" else None
        self.aiml.reset()
        # Keep rolling continuity visually on chart, advance 1 step in new scenario.
        self._tick += 1
        self._current = self._run_sim_step(record_truth=True)
        return self._current

    def step(self) -> dict[str, Any]:
        self._tick += 1
        if self._trip is not None:
            # Pump has tripped: nothing runs any more, only temperatures decay.
            self._current = stopped_state(self._current, tick=self._tick, scenario=self._scenario, trip=self._trip)
            self._history.append(self._current)
            return self._current
        self._current = self._run_sim_step(record_truth=True)
        return self._current

    def ingest(self, reading: dict[str, Any]) -> dict[str, Any]:
        """Ingest external telemetry reading via real `twinforge.Engine` (zero truth)."""
        self._tick += 1
        load_pct = float(reading["load_pct"])
        load_pu = _clamp(load_pct / 100.0, 0.0, 1.5)
        amb = float(reading.get("ambient_temp_c", 28.0))
        speed_rpm = float(reading.get("speed_rpm", 2900.0))

        # Estimate healthy expected signals via Baseline for auxiliary pump signals omitted in external 6-sensor payload.
        row = {
            "timestamp": self._next_ts(),
            "load": load_pu,
            "ambient_temp": amb,
            "vibration": reading.get("vibration_mm_s"),
            "bearing_temp": reading.get("bearing_temp_c"),
            "motor_current": reading.get("motor_current_a"),
            "discharge_pressure": reading.get("discharge_pressure_bar"),
            "suction_pressure": reading.get("suction_pressure_bar"),
            "flow_rate": reading.get("flow_m3h"),
            "rpm": speed_rpm,
            "motor_temp": reading.get("motor_temp_c") if reading.get("motor_temp_c") is not None else (34.0 + 25.0 * load_pu + 0.65 * (amb - 25.0)),
            "seal_leakage": reading.get("seal_leakage_ml_min") if reading.get("seal_leakage_ml_min") is not None else (0.45 + 0.1 * load_pu),
        }
        self._current = self._process_aiml_row(row, scenario="external_feed", load_pct=load_pct, amb=amb, speed_rpm=speed_rpm)
        return self._current

    def _next_ts(self) -> str:
        self._ts_cursor += timedelta(seconds=60)
        return self._ts_cursor.isoformat()

    def _run_sim_step(self, *, record_truth: bool) -> dict[str, Any]:
        t = self._tick
        sc = self._scenario
        load_pct = (92.0 + self._rng.uniform(-2.0, 2.0)) if sc == "high_load_normal" else 60.0 + 8.0 * math.sin(t / 25.0) + self._rng.gauss(0.0, 1.5)
        load_pct = _clamp(load_pct, 15.0, 120.0)
        load_pu = _clamp(load_pct / 100.0, 0.15, 1.4)
        amb = 28.0 + 4.0 * math.sin(t / 60.0)

        signals = self._pump_steady(np.array([load_pu]), np.array([amb]), self._np_rng)

        fault_meta = ALL_FAULTS.get(sc)
        progress = 0.0
        if fault_meta is not None:
            progress = _clamp((t - self._start_tick) / FAULT_TICKS, 0.0, 1.0)
            signals = self._apply_fault(signals, sc, np.array([progress]), self._np_rng)
            effects = CASCADE_EFFECTS.get(sc)
            if effects:
                # Secondary damage: the failing part hurts its neighbours as it nears total failure.
                c = cascade_strength(progress)
                for sig, delta in effects.get("add", {}).items():
                    if sig in signals:
                        signals[sig] = signals[sig] + delta * c
                for sig, amp in effects.get("erratic", {}).items():
                    if sig in signals:
                        signals[sig] = signals[sig] + amp * c * self._np_rng.normal(0.0, 1.0, size=np.shape(signals[sig]))
        elif sc == "sensor_stuck":
            prev_vib = self._last_telemetry.get("vibration_mm_s", float(signals["vibration"][0]))
            signals["vibration"][0] = prev_vib
        elif sc == "sensor_dropout":
            signals["bearing_temp"][0] = np.nan
        elif sc == "sensor_drift":
            signals["bearing_temp"][0] += 0.25 * (t - self._start_tick)

        row: dict[str, Any] = {
            "timestamp": self._next_ts(),
            "load": float(load_pu),
            "ambient_temp": float(amb),
        }
        for k, arr in signals.items():
            v = float(arr[0])
            row[k] = None if np.isnan(v) else v

        state = self._process_aiml_row(
            row,
            scenario=sc,
            load_pct=load_pct,
            amb=amb,
            speed_rpm=float(signals["rpm"][0]),
        )

        tripped_now = should_trip(sc, progress, float(signals["motor_temp"][0]) if "motor_temp" in signals else None, state["components"])

        if record_truth:
            truth_rul = max(0.5, (1.0 - progress) * FAULT_TICKS * HOURS_PER_TICK) if fault_meta else NOMINAL_LIFE_H
            detected = (state["diagnosis"] is not None and not state["diagnosis"]["sensor_fault"]) or state["status"] != "normal"
            self.truth.add(
                tick=state["tick"],
                episode=self._episode,
                scenario=sc,
                truth_rul=truth_rul,
                progress=progress,
                fault_active=bool(fault_meta) and progress > 0.0,
                pred=state["rul_hours"],
                detected=detected,
                warned=state["status"] != "normal",
            )
        if tripped_now:
            self._trip = trip_info(sc, self._tick)
            state = stopped_state(state, tick=self._tick, scenario=sc, trip=self._trip)
            if self._history:
                self._history[-1] = state  # replace this tick's running snapshot
        return state

    def _process_aiml_row(
        self,
        row: dict[str, Any],
        *,
        scenario: str,
        load_pct: float,
        amb: float,
        speed_rpm: float,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        snap = self.aiml.ingest([row])

        # Compute expected healthy signals from Ridge Baseline (no truth used)
        import pandas as pd

        ctx_df = pd.DataFrame([{"load": row["load"], "ambient_temp": row["ambient_temp"]}])
        exp_df = self.aiml.baseline.expected(ctx_df)
        expected = {
            b_sig: round(float(exp_df[a_sig].iloc[0]), 3)
            for b_sig, a_sig in _SENSOR_TO_AIML.items()
            if a_sig in exp_df.columns
        }
        expected_extra = {
            b_sig: round(float(exp_df[a_sig].iloc[0]), 3)
            for b_sig, a_sig in _EXTRA_SENSOR_TO_AIML.items()
            if a_sig in exp_df.columns
        }

        raw_flags = self.aiml.latest_flags or {}
        quality = {
            b_sig: _QUALITY_MAP.get(raw_flags.get(a_sig, "ok"), "ok")
            for b_sig, a_sig in _SENSOR_TO_AIML.items()
        }
        quality_extra = {
            b_sig: _QUALITY_MAP.get(raw_flags.get(a_sig, "ok"), "ok")
            for b_sig, a_sig in _EXTRA_SENSOR_TO_AIML.items()
        }

        measured = {
            b_sig: (None if row.get(a_sig) is None else round(float(row[a_sig]), 3))
            for b_sig, a_sig in _SENSOR_TO_AIML.items()
        }
        measured_extra = {
            b_sig: (None if row.get(a_sig) is None else round(float(row[a_sig]), 3))
            for b_sig, a_sig in _EXTRA_SENSOR_TO_AIML.items()
        }

        # Aggregate 9 AI/ML components -> 5 Backend UI subsystem components
        aiml_comps = snap.get("components", {})
        components: list[dict[str, Any]] = []
        comp_risks: list[float] = []
        comp_anomalies: list[float] = []
        comp_indices: dict[str, float] = {}
        for bid, bname in _BACKEND_COMP_META:
            group = _COMP_GROUPS[bid]
            sub = [aiml_comps[c] for c in group if c in aiml_comps]
            worst_idx = max((float(s.get("index", 0.0)) for s in sub), default=0.0)
            worst_z = max((float(s.get("anomaly_score", 0.0)) for s in sub), default=0.0)
            any_alert = any(bool(s.get("alert", False)) for s in sub)
            comp_indices[bid] = worst_idx
            h = _clamp(1.0 - min(worst_idx, 1.0), 0.0, 1.0)
            r = _clamp(1.0 - h, 0.0, 1.0)
            if any_alert and r < self.thr["warning_risk"]:
                r = self.thr["warning_risk"] + 0.05
                h = 1.0 - r
            st = "critical" if r >= self.thr["critical_risk"] else ("warning" if (r >= self.thr["warning_risk"] or any_alert) else "normal")
            components.append({"id": bid, "name": bname, "health": round(h, 3), "status": st, "risk": round(r, 3)})
            comp_risks.append(r)
            comp_anomalies.append(worst_z)

        risk = _clamp(max(comp_risks, default=0.0), 0.0, 1.0)
        health_score = _clamp(min(c["health"] for c in components), 0.0, 1.0)
        anomaly_norm = _clamp(max(comp_anomalies, default=0.0) / 10.0, 0.0, 1.0)

        dx_raw = self.aiml.latest_diagnosis or {}
        dx_status = dx_raw.get("status", "normal")
        diagnosis = None
        if dx_status == "sensor_fault":
            faulty = dx_raw.get("faulty_sensors", [])
            lbl_sens = _AIML_TO_SENSOR.get(faulty[0], faulty[0]) if faulty else "sensor"
            diagnosis = {
                "component": None,
                "failure_mode": "sensor_fault",
                "label": f"Sensor fault: {lbl_sens}",
                "confidence": 0.9,
                "sensor_fault": True,
                "evidence": dx_raw.get("reasons", [])[:4],
            }
        elif dx_status == "alert" or dx_raw.get("likely_source"):
            src_aiml = dx_raw.get("likely_source")
            b_comp = _AIML_TO_BACKEND_COMP.get(str(src_aiml), "bearings")
            fm_mode = str(dx_raw.get("likely_failure_mode") or "degradation")
            cands = dx_raw.get("failure_candidates", [])
            conf = float(cands[0].get("score", 0.78)) if cands else 0.78
            label = ALL_FAULTS.get(fm_mode, {}).get("label", fm_mode.replace("_", " ").title())
            raw_chain = dx_raw.get("causal_chain") or [src_aiml]
            mapped_chain: list[str] = []
            for item in raw_chain:
                mapped = _AIML_TO_BACKEND_COMP.get(str(item), b_comp)
                if mapped not in mapped_chain:
                    mapped_chain.append(mapped)
            for e in GRAPH["edges"]:
                if e["from"] in mapped_chain and e["to"] not in mapped_chain:
                    mapped_chain.append(e["to"])
            diagnosis = {
                "component": b_comp,
                "failure_mode": fm_mode,
                "label": label,
                "confidence": round(_clamp(conf, 0.35, 0.98), 2),
                "sensor_fault": False,
                "evidence": dx_raw.get("reasons", [])[:4],
                "causal_chain": mapped_chain,
            }

        status = "normal"
        if risk >= self.thr["critical_risk"] or any(c["status"] == "critical" for c in components):
            status = "critical"
        elif risk >= self.thr["warning_risk"] or any(c["status"] == "warning" for c in components) or (diagnosis and not diagnosis["sensor_fault"]):
            status = "warning"
        if status == "critical" and diagnosis and diagnosis["sensor_fault"]:
            # A faulty instrument is not a failing pump: warn the operator to verify the reading, never "critical".
            status = "warning"

        # Query real AI/ML forecast on primary affected AI/ML component
        target_aiml = str(dx_raw.get("likely_source") or "bearing")
        fc_aiml = self.aiml.forecast(target_aiml)
        if fc_aiml.get("status") == "degrading" and fc_aiml.get("rul_h") is not None:
            p50 = float(fc_aiml["rul_h"])
            p10 = float(fc_aiml.get("rul_low_h") or p50 * 0.75)
            p25 = float(fc_aiml.get("rul_p25_h") or (0.65 * p50 + 0.35 * p10))
            p90 = float(fc_aiml.get("rul_high_h") or p50 * 1.35)
            if fc_aiml.get("risk_in_horizon") is not None:
                risk = _clamp(max(risk, float(fc_aiml["risk_in_horizon"])), 0.0, 1.0)
        else:
            p50 = round(max(1.0, NOMINAL_LIFE_H * health_score), 1)
            p10 = round(max(0.5, p50 * 0.85), 1)
            p25 = round(max(p10, 0.65 * p50 + 0.35 * p10), 1)
            p90 = round(min(NOMINAL_LIFE_H * 1.15, p50 * 1.15), 1)

        rul_hours = {"p10": round(min(p10, p50), 1), "p50": round(p50, 1), "p90": round(max(p90, p50), 1)}
        rul_p25_h = round(min(p50, max(rul_hours["p10"], p25)), 1)

        alerts: list[dict[str, Any]] = []
        now_ms = int(time.time() * 1000)
        if diagnosis:
            lvl = "critical" if status == "critical" else "warning"
            alerts.append({
                "id": f"{diagnosis['failure_mode']}-{self._tick}",
                "level": lvl,
                "message": diagnosis["label"] if diagnosis["sensor_fault"] else f"{diagnosis['label']} developing in {diagnosis['component']}",
                "ts": now_ms,
            })

        # Run the 4 AI/ML intelligent agents (Diagnosis, Prediction, Simulation, Maintenance)
        adv_rec = self.aiml.advise(target_aiml)
        self.agent_service.run_cycle(
            snapshot=snap,
            diagnosis=dx_raw,
            forecast=fc_aiml,
            recommendation=adv_rec,
        )

        state: dict[str, Any] = {
            "ts": now_ms,
            "tick": self._tick,
            "twin_clock": self._ts_cursor.isoformat(),
            "scenario": scenario,
            "status": status,
            "health_score": round(health_score, 3),
            "anomaly_score": round(anomaly_norm, 3),
            "risk": round(risk, 3),
            "rul_hours": rul_hours,
            "rul_p25_h": rul_p25_h,
            "telemetry": {
                **measured,
                **measured_extra,
                "speed_rpm": round(speed_rpm, 1),
                "ambient_temp_c": round(amb, 1),
                "load_pct": round(load_pct, 1),
            },
            "expected": expected,
            "quality": quality,
            "expected_extra": expected_extra,
            "quality_extra": quality_extra,
            "components": components,
            "diagnosis": diagnosis,
            "alerts": alerts,
            "cycle_ms": round((time.perf_counter() - t0) * 1000.0, 3),
            "playing": True,
            "speed": 1.0,
            "pump_state": "running",
            "trip": None,
        }
        self._last_telemetry = {k: v for k, v in measured.items() if v is not None}
        self._history.append(state)
        return state

    def recommendation(self) -> dict[str, Any]:
        s = self._current
        if s.get("pump_state") == "tripped" and s.get("trip"):
            return tripped_recommendation(s, self.costs["failure_usd"])
        dx = s["diagnosis"]
        comp = dx["component"] if dx and not dx["sensor_fault"] else None
        if dx and dx["sensor_fault"]:
            sensor = dx["label"].split("Sensor fault: ")[-1]
            return {
                "action": f"Inspect and recalibrate: {sensor} (pump hardware healthy)",
                "urgency": "warning",
                "component": None,
                "confidence": dx["confidence"],
                "explanation": [f"Diagnosis: {dx['label']}", *dx["evidence"]],
                "cost_if_ignored_usd": 0,
            }
        target = comp or "pump"
        action = (
            f"Stop and service {target} now"
            if s["status"] == "critical"
            else (f"Schedule {target} maintenance within 72h" if s["status"] == "warning" else "Continue normal operation")
        )

        # Invoke AI/ML cost/downtime timing optimizer (`src/twinforge/decide/optimizer.py`).
        target_aiml = str((self.aiml.latest_diagnosis or {}).get("likely_source") or "bearing")
        cur_idx = 0.0
        rate_per_h = 0.0
        try:
            snap_aiml = self.aiml.state.snapshot()
            cur_idx = float((snap_aiml.get("components", {}).get(target_aiml) or {}).get("index", 0.0))
            rate_per_h = max(0.0, float(self.aiml.forecast(target_aiml).get("rate_per_h") or 0.0))
        except Exception:
            cur_idx = max(0.0, 1.0 - float(s["health_score"]))
        opt = self._optimize_timing(
            current_index=cur_idx,
            rate_per_h=rate_per_h,
            maintenance_cfg={
                "repair_cost": self.costs["planned_maintenance_usd"],
                "failure_cost": self.costs["failure_usd"],
                "lead_time_h": float(self.profile["maintenance"].get("lead_time_h", 12)),
            },
            horizon_h=72,
            downtime_planned_h=float(self.costs["planned_downtime_hours"]),
            downtime_failure_h=float(self.costs["failure_downtime_hours"]),
        )
        opt_h = int(opt["optimal_repair_at_h"]) if opt.get("optimal_repair_at_h") is not None else None
        exp_cost = int(round(float(opt["expected_cost"]))) if opt.get("expected_cost") is not None else None
        dt_avoided = float(opt["downtime_avoided_h"]) if opt.get("downtime_avoided_h") is not None else None

        expl = (
            [
                f"Diagnosis: {dx['label']}",
                *dx["evidence"],
                f"Estimated RUL {s['rul_hours']['p50']} h (P10 {s['rul_hours']['p10']}, P90 {s['rul_hours']['p90']})",
                f"Failure risk {s['risk']:.0%}",
                f"Cost-optimal repair window: within {opt_h}h (expected cost ${exp_cost:,}, {dt_avoided:.1f}h downtime avoided)" if opt_h is not None else "Cost-optimal timing evaluated",
            ]
            if dx and s["status"] != "normal"
            else ["All signals track physics-informed RidgeCV baseline expectation."]
        )
        return {
            "action": action,
            "urgency": s["status"],
            "component": comp,
            "confidence": dx["confidence"] if dx else 0.92,
            "explanation": expl,
            "cost_if_ignored_usd": int(round(s["risk"] * self.costs["failure_usd"])) if s["status"] != "normal" else 0,
            "optimal_repair_at_h": opt_h,
            "expected_cost_usd": exp_cost,
            "downtime_avoided_h": dt_avoided,
            "optimizer_assumptions": list(opt.get("assumptions", [])),
        }

    def whatif(
        self,
        load_delta_pct: float = 0,
        ambient_delta_c: float = 0,
        delay_maintenance_days: float = 0,
        component: str = "bearings",
        extra_damage_pct: float = 0,
        sensor_fault: str = "none",
        repair_at_h: Optional[float] = None,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        s = self._current
        rul0, risk0 = float(s["rul_hours"]["p50"]), float(s["risk"])
        load_factor = _clamp(1.0 + float(load_delta_pct) / 100.0, 0.3, 1.5)
        extra_damage = _clamp(float(extra_damage_pct) / 100.0, 0.0, 0.8)

        comp_group = _COMP_GROUPS.get(component)
        default_aiml = comp_group[0] if comp_group else "bearing"
        target_aiml = str((self.aiml.latest_diagnosis or {}).get("likely_source") or default_aiml)
        rep_int = int(round(_clamp(float(repair_at_h), 0.0, 336.0))) if repair_at_h is not None else None
        sim_out = self.aiml.what_if(
            target_aiml,
            load_factor=load_factor,
            ambient_delta=float(ambient_delta_c),
            extra_damage=extra_damage,
            repair_at_h=min(48, rep_int) if rep_int is not None else None,
            hours=48,
        )["modified"]

        # Combine physical load^3 acceleration, component degradation shock, maintenance delay, and repair window
        accel = (load_factor ** 3.0) * max(0.1, 1.0 + 0.02 * float(ambient_delta_c))
        dmg_factor = max(0.2, 1.0 - extra_damage)
        sensor_pen = 0.08 if sensor_fault != "none" else 0.0
        rul1 = max(1.0, (rul0 * dmg_factor) / accel - float(delay_maintenance_days) * 24.0)
        risk1 = _clamp(1.0 - (1.0 - risk0) ** (rul0 / rul1) + sensor_pen, 0.0, 1.0)
        if sim_out.get("hours_to_limit") is not None and rep_int is None:
            rul1 = min(rul1, max(1.0, float(sim_out["hours_to_limit"]) * 1.5))
        if rep_int is not None and rep_int < rul1:
            risk1 = _clamp(min(risk1, 0.08 + 0.02 * (rep_int / max(rul1, 1.0))), 0.0, 1.0)
            rul1 = max(rul1, NOMINAL_LIFE_H * 0.85)

        def pack(rul: float, rsk: float) -> dict[str, Any]:
            dt = (1.0 - rsk) * self.costs["planned_downtime_hours"] + rsk * self.costs["failure_downtime_hours"]
            cost = (1.0 - rsk) * self.costs["planned_maintenance_usd"] + rsk * self.costs["failure_usd"]
            return {"rul_hours": round(rul, 1), "risk": round(rsk, 3), "downtime_hours": round(dt, 1), "cost_usd": int(round(cost))}

        def _risk_only(lf: float, ad: float, dd: float, ed: float = 0.0, sf: str = "none", rh: Optional[int] = None) -> float:
            acc = (lf ** 3.0) * max(0.1, 1.0 + 0.02 * ad)
            r_eff = max(1.0, (rul0 * max(0.2, 1.0 - ed)) / acc - dd * 24.0)
            base_r = _clamp(1.0 - (1.0 - risk0) ** (rul0 / r_eff) + (0.08 if sf != "none" else 0.0), 0.0, 1.0)
            if rh is not None and rh < r_eff:
                return _clamp(min(base_r, 0.08 + 0.02 * (rh / max(r_eff, 1.0))), 0.0, 1.0)
            return base_r

        factors = [
            {"name": "Operating load", "weight": round(_risk_only(load_factor, 0.0, 0.0) - risk0, 3)},
            {"name": "Ambient temperature", "weight": round(_risk_only(1.0, float(ambient_delta_c), 0.0) - risk0, 3)},
            {"name": "Maintenance delay", "weight": round(_risk_only(1.0, 0.0, float(delay_maintenance_days)) - risk0, 3)},
        ]
        if extra_damage_pct > 0:
            factors.append({"name": f"{component} degradation (+{extra_damage_pct:.0f}%)", "weight": round(_risk_only(1.0, 0.0, 0.0, extra_damage) - risk0, 3)})
        if sensor_fault != "none":
            factors.append({"name": f"Sensor disruption ({sensor_fault})", "weight": round(_risk_only(1.0, 0.0, 0.0, 0.0, sensor_fault) - risk0, 3)})
        if rep_int is not None:
            factors.append({
                "name": f"Planned repair (@ {rep_int}h)",
                "weight": round(
                    _risk_only(load_factor, float(ambient_delta_c), float(delay_maintenance_days), extra_damage, sensor_fault, rep_int)
                    - _risk_only(load_factor, float(ambient_delta_c), float(delay_maintenance_days), extra_damage, sensor_fault, None),
                    3,
                ),
            })

        traj = []
        for d in range(15):
            b_r = round(_clamp(1.0 - (1.0 - risk0) ** (1.0 + d * 24.0 / max(rul0, 1.0)), 0.0, 1.0), 3)
            if rep_int is not None and d * 24 >= rep_int:
                s_r = round(_clamp(0.05 + 0.01 * max(0.0, d - rep_int / 24.0), 0.0, 1.0), 3)
            else:
                s_r = round(_clamp(1.0 - (1.0 - risk1) ** (1.0 + d * 24.0 / max(rul1, 1.0)), 0.0, 1.0), 3)
            traj.append({"day": d, "baseline_risk": b_r, "scenario_risk": s_r})

        comp = (s["diagnosis"] or {}).get("component") or component or "pump"
        crit, warn = self.thr["critical_risk"], self.thr["warning_risk"]
        if sensor_fault != "none" and risk1 < crit:
            rec = f"Validate {sensor_fault} sensor channel and schedule {comp} inspection"
        else:
            rec = (
                f"Schedule {comp} replacement immediately"
                if risk1 >= crit
                else (f"Schedule {comp} maintenance within 72 hours" if risk1 >= warn else "Continue monitoring")
            )
        res_packed = pack(rul1, risk1)
        dt_avoided = round(max(0.0, self.costs["failure_downtime_hours"] - res_packed["downtime_hours"]), 1)
        net_savings = int(round(max(0.0, self.costs["failure_usd"] - res_packed["cost_usd"])))
        extrap = (
            bool(sim_out.get("extrapolating", False))
            or abs(float(load_delta_pct)) >= 35.0
            or abs(float(ambient_delta_c)) >= 20.0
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
            "baseline": pack(rul0, risk0),
            "result": res_packed,
            "downtime_avoided_h": dt_avoided,
            "net_savings_usd": net_savings,
            "recommendation": rec,
            "factors": factors,
            "trajectory": traj,
            "extrapolating": extrap,
            "assumptions": list(sim_out.get("assumptions", [])),
            "compute_ms": round((time.perf_counter() - t0) * 1000.0, 3),
        }

    def forecast(self, n: int = 120) -> dict[str, Any]:
        h = self.history(n)
        return {
            "rul_hours": self._current["rul_hours"],
            "risk": self._current["risk"],
            "series": [
                {
                    "tick": x["tick"],
                    "risk": x["risk"],
                    "rul_p50": x["rul_hours"]["p50"],
                    "rul_p10": x["rul_hours"]["p10"],
                    "rul_p90": x["rul_hours"]["p90"],
                }
                for x in h
            ],
        }

    def rul_vs_truth(self, n: int = 300) -> dict[str, Any]:
        rows = list(self.truth.rows)[-n:]
        series = [
            {
                "tick": r["tick"],
                "scenario": r["scenario"],
                "truth_rul": round(r["truth_rul"], 1),
                "predicted_p50": r["p50"],
                "predicted_p10": r["p10"],
                "predicted_p90": r["p90"],
            }
            for r in rows
        ]
        if not rows:
            return {"series": [], "summary": {"mae_h": None, "coverage": None, "n": 0}, "note": NOTE_TRUTH}
        mae = sum(abs(r["p50"] - r["truth_rul"]) for r in rows) / len(rows)
        cov = sum(1 for r in rows if r["p10"] <= r["truth_rul"] <= r["p90"]) / len(rows)
        return {"series": series, "summary": {"mae_h": round(mae, 1), "coverage": round(cov, 3), "n": len(rows)}, "note": NOTE_TRUTH}

    def metrics(self) -> dict[str, Any]:
        rows = list(self.truth.rows)
        out: dict[str, Any] = {
            "samples": len(rows),
            "precision": None,
            "recall": None,
            "f1": None,
            "false_alarm_rate": None,
            "detection_latency_s": None,
            "rul_mae_h": None,
            "warning_lead_time_h": None,
        }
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
