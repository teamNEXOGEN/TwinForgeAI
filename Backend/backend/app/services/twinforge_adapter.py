"""Adapter bridging Backend EngineProtocol to the real AI/ML `src/twinforge` Engine."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import os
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
from .scenario_catalog import (
    list_scenario_metadata,
    list_scenario_names,
    load_scenario_catalog,
    scenario_public_metadata,
)
from .simulated_engine import (
    FAULTS,
    GRAPH,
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
_EXTRA_QUALITY_MAP = {
    "ok": "ok",
    "stuck": "stuck",
    "missing": "missing",
    "out_of_range": "missing",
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


class _EpisodeScaleRng:
    """Wrap numpy Generator so fault scale stays constant across batches while noise stays fresh."""

    def __init__(self, rng: np.random.Generator, scale: np.ndarray) -> None:
        self._rng = rng
        self._scale = scale

    def uniform(self, low: float = 0.0, high: float = 1.0, size: Any = None) -> np.ndarray:
        return self._scale

    def normal(self, loc: float = 0.0, scale: float = 1.0, size: Any = None) -> Any:
        return self._rng.normal(loc, scale, size=size)


class TwinForgeAdapter:
    """EngineProtocol adapter powered by `twinforge.Engine`, `PumpFaultClassifier`, `RULForecaster`, and `AgentService`."""

    def __init__(
        self,
        seed: int = 42,
        history_size: int = 600,
        costs: Optional[dict[str, Any]] = None,
        thresholds: Optional[dict[str, Any]] = None,
        models_dir: Optional[str | Path] = None,
        samples_per_tick: int = 30,
        warmup_h: float = 20.0,
        fault_onset_h: float = 4.0,
        episode_fail_h: float = 48.0,
        anomaly_smooth: Optional[int] = None,
        anomaly_persist: Optional[int] = None,
    ) -> None:
        ensure_aiml_src_on_path()
        from twinforge import Engine as AiMlEngine  # type: ignore
        from twinforge.anomaly import diagnose_fault, trailing_z_std  # type: ignore
        from twinforge.decide import optimize_maintenance_timing, recommend  # type: ignore
        from twinforge.predict import trend as trend_mod  # type: ignore
        from twinforge.profile import load_profile  # type: ignore
        from twinforge.simulate.faults import apply_pump_fault_effects, degradation_curve  # type: ignore
        from twinforge.simulate.pump_model import simulate_healthy_pump_signals  # type: ignore
        from twinforge.state.baseline import Baseline  # type: ignore
        from twinforge.whatif import simulate_counterfactual  # type: ignore

        self._diagnose_fault = diagnose_fault
        self._trailing_z_std = trailing_z_std
        self._trend_forecast = trend_mod.forecast
        self._recommend_fn = recommend
        self._apply_fault = apply_pump_fault_effects
        self._degradation_curve = degradation_curve
        self._pump_steady = simulate_healthy_pump_signals
        self._optimize_timing = optimize_maintenance_timing
        self._baseline_cls = Baseline
        self._simulate_counterfactual = simulate_counterfactual

        self.seed = int(seed)
        self.samples_per_tick = max(1, int(samples_per_tick))
        self.warmup_h = max(1.0, float(warmup_h))
        self.fault_onset_h = max(0.5, float(fault_onset_h))
        self.episode_fail_h = max(self.fault_onset_h + 1.0, float(episode_fail_h))
        self.costs = costs or {
            "planned_maintenance_usd": 4200,
            "planned_downtime_hours": 6,
            "failure_usd": 18000,
            "failure_downtime_hours": 48,
        }
        self.thr = thresholds or {"warning_risk": 0.30, "critical_risk": 0.70}
        self.profile = load_profile()
        if anomaly_smooth is not None:
            self.profile["anomaly"]["smooth"] = int(anomaly_smooth)
        if anomaly_persist is not None:
            self.profile["anomaly"]["persist"] = int(anomaly_persist)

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
        self._scenario_catalog = load_scenario_catalog()
        self._inject_severity: float = 1.0
        self._inject_onset_offset_h: float = 0.0
        self._inject_seed: Optional[int] = None
        self._cum_load_damage: float = 0.0
        self._start_tick = 0
        self._held_stuck: float | None = None
        self._last_telemetry: dict[str, float] = {}
        self._ts_cursor = datetime(2027, 1, 1, tzinfo=timezone.utc)
        self._scenario_start_ts = self._ts_cursor
        self._scenario_elapsed_min = 0
        self._speed = 1.0
        self._fault_scale = np.ones(4, dtype=float)
        self._last_target_aiml = "bearing"
        self._last_fc_aiml: dict[str, Any] = {}
        self._current_v2: dict[str, Any] = {}
        self._scheduled_repairs: list[dict[str, Any]] = []
        self._executed_repairs: list[dict[str, Any]] = []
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
        """Verify manifest versions/checksums, load required model files cleanly, and run prediction self-tests."""
        from twinforge.anomaly.classifier import PumpFaultClassifier  # type: ignore
        from twinforge.predict import clear_forecaster_cache  # type: ignore
        from twinforge.predict.forecaster import RULForecaster  # type: ignore
        from twinforge.utils.model_io import verify_manifest, verify_or_recover_models  # type: ignore

        models_dir = Path(self.aiml.models_dir)
        tag = self._model_tag
        errors: list[str] = []
        models_out: list[dict[str, Any]] = []

        manifest_report: dict[str, Any] | None = None
        if (models_dir / "manifest.json").is_file():
            auto_retrain = os.environ.get("TWINFORGE_AUTO_RETRAIN", "").lower() in ("1", "true", "yes")
            manifest_report = verify_manifest(models_dir)
            if not manifest_report["ok"] and auto_retrain and manifest_report["mismatches"]:
                manifest_report = verify_or_recover_models(models_dir, on_mismatch="retrain")
                if manifest_report.get("ok"):
                    clear_forecaster_cache()
                    self.aiml.fault_classifier = PumpFaultClassifier.load(models_dir)
                    self.aiml.rul_forecaster = RULForecaster.load(models_dir)
            if manifest_report and manifest_report.get("mismatches"):
                for err in manifest_report["errors"]:
                    if err not in errors:
                        errors.append(err)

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

    def calibration_status(self) -> dict[str, Any]:
        return self.aiml.calibration_status()

    def calibrate(
        self,
        rows: Optional[list[dict[str, Any]]] = None,
        *,
        min_samples: int = 120,
        min_load_span: float = 0.08,
        force: bool = False,
    ) -> dict[str, Any]:
        """Validate a healthy calibration window, refit baseline, and refresh live state."""
        if rows is not None and len(rows) > 0:
            rev_sensor = {v: k for k, v in _SENSOR_TO_AIML.items()}
            rev_extra = {v: k for k, v in _EXTRA_SENSOR_TO_AIML.items()}
            aiml_rows: list[dict[str, Any]] = []
            for idx, r in enumerate(rows):
                item: dict[str, Any] = {
                    "timestamp": r.get("timestamp") or (self._ts_cursor + timedelta(seconds=60 * (idx + 1))).isoformat(),
                }
                if "load" in r and r["load"] is not None:
                    item["load"] = float(r["load"])
                elif "load_pct" in r and r["load_pct"] is not None:
                    item["load"] = float(r["load_pct"]) / 100.0
                if "ambient_temp" in r and r["ambient_temp"] is not None:
                    item["ambient_temp"] = float(r["ambient_temp"])
                elif "ambient_temp_c" in r and r["ambient_temp_c"] is not None:
                    item["ambient_temp"] = float(r["ambient_temp_c"])
                for a_sig, b_sig in rev_sensor.items():
                    val = r.get(a_sig, r.get(b_sig))
                    if val is not None:
                        item[a_sig] = float(val)
                for a_sig, b_sig in rev_extra.items():
                    val = r.get(a_sig, r.get(b_sig))
                    if val is not None:
                        item[a_sig] = float(val)
                aiml_rows.append(item)
            win_df = pd.DataFrame(aiml_rows)
        else:
            if not force:
                cur_status = getattr(self.aiml.state, "status", "normal")
                dx = getattr(self.aiml, "latest_diagnosis", None) or {}
                bad_flags = {
                    k: v
                    for k, v in (getattr(self.aiml, "latest_flags", None) or {}).items()
                    if v and v != "ok"
                }
                if cur_status != "normal" or dx.get("status") == "sensor_fault" or bad_flags:
                    detail = dx.get("likely_failure_mode") or dx.get("status") or cur_status
                    extra = f" (bad sensors: {bad_flags})" if bad_flags else ""
                    msg = f"Calibration refused: live twin window has active {cur_status} condition ({detail}){extra}."
                    self.aiml.calibration = {**self.aiml.calibration, "refusal_reason": msg}
                    raise ValueError(msg)
            win_df = self.aiml.buffer.tail(max(int(min_samples), len(self.aiml.buffer))).copy()

        cal = self.aiml.calibrate(
            win_df,
            min_samples=int(min_samples),
            min_load_span=float(min_load_span),
            force=bool(force),
        )
        # Re-hydrate rolling buffer with warmup context so live ticks resume seamlessly
        self._ingest_warmup_batch()
        self._tick += 1
        self._current = self._run_sim_step(record_truth=False)
        return cal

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
            "twin_time": self._twin_time_dict(),
        }

    def _twin_time_dict(self) -> dict[str, Any]:
        hours = round(max(0.0, (self._ts_cursor - self._scenario_start_ts).total_seconds() / 3600.0), 4)
        return {"iso": self._ts_cursor.isoformat(), "hours": hours}

    @property
    def episode(self) -> int:
        return self._episode

    def scenarios(self, include_extended: bool = True) -> list[str]:
        self._scenario_catalog = load_scenario_catalog()
        return list_scenario_names(include_extended=include_extended)

    def scenario_metadata(self, include_extended: bool = True) -> list[dict[str, Any]]:
        self._scenario_catalog = load_scenario_catalog()
        return list_scenario_metadata(include_extended=include_extended)

    def current(self) -> dict[str, Any]:
        return self._current

    def current_v2(self) -> dict[str, Any]:
        return self._current_v2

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

    def _ingest_warmup_batch(self) -> None:
        """Seed healthy 60s baseline history once before scenario t=0 without recording truth."""
        n_w = int(round(self.warmup_h * 60))
        if n_w <= 0:
            self._scenario_start_ts = self._ts_cursor
            return
        t_w = np.arange(1, n_w + 1, dtype=float) / 60.0
        load_w = np.clip(0.75 + 0.30 * np.sin(2.0 * np.pi * t_w / 24.0) + self._np_rng.normal(0.0, 0.03, n_w), 0.2, 1.45)
        amb_w = 28.0 + 8.0 * np.sin(2.0 * np.pi * (t_w - 3.0) / 24.0) + self._np_rng.normal(0.0, 0.3, n_w)
        sig_w = self._pump_steady(load_w, amb_w, self._np_rng)
        rows_w: list[dict[str, Any]] = []
        base_ts = self._ts_cursor
        for i in range(n_w):
            ts_i = base_ts + timedelta(seconds=60 * (i + 1))
            r: dict[str, Any] = {
                "timestamp": ts_i.isoformat(),
                "load": float(load_w[i]),
                "ambient_temp": float(amb_w[i]),
            }
            for k, arr in sig_w.items():
                r[k] = float(arr[i])
            rows_w.append(r)
        self._ts_cursor = base_ts + timedelta(seconds=60 * n_w)
        self._scenario_start_ts = self._ts_cursor
        self.aiml.ingest(rows_w)
        last_row = rows_w[-1]
        self._last_telemetry = {
            b_sig: round(float(last_row[a_sig]), 3)
            for b_sig, a_sig in _SENSOR_TO_AIML.items()
            if a_sig in last_row
        }

    def reset(self) -> dict[str, Any]:
        self._episode += 1
        self._tick = 0
        self._scenario = "normal_operation"
        self._inject_severity = 1.0
        self._inject_onset_offset_h = 0.0
        self._inject_seed = None
        self._cum_load_damage = 0.0
        self._start_tick = 0
        self._trip = None
        self._held_stuck = None
        self._last_telemetry = {}
        self._history.clear()
        self.truth.clear()
        self._scheduled_repairs.clear()
        self._executed_repairs.clear()
        self._ts_cursor = datetime(2027, 1, 1, tzinfo=timezone.utc)
        self._scenario_elapsed_min = 0
        self._fault_scale = np.ones(4, dtype=float)
        self._last_target_aiml = "bearing"
        self._last_fc_aiml = {}
        self._rng = random.Random(self.seed)
        self._np_rng = np.random.default_rng(self.seed)
        self.aiml.reset()

        self._ingest_warmup_batch()
        self._tick += 1
        self._current = self._run_sim_step(record_truth=False)
        return self._current

    def inject(
        self,
        name: str,
        *,
        severity: float = 1.0,
        onset_offset_h: float = 0.0,
        seed: Optional[int] = None,
    ) -> dict[str, Any]:
        self._scenario_catalog = load_scenario_catalog()
        if name not in self._scenario_catalog:
            raise KeyError(name)
        sev = float(severity)
        off_h = float(onset_offset_h)
        if not math.isfinite(sev) or not (0.0 <= sev <= 1.0):
            raise ValueError("severity must be a finite float in [0.0, 1.0]")
        if not math.isfinite(off_h):
            raise ValueError("onset_offset_h must be finite")
        if seed is not None and int(seed) < 0:
            raise ValueError("seed must be >= 0")

        vib_prev = self._last_telemetry.get("vibration_mm_s")
        self._episode += 1
        self._scenario = name
        self._inject_severity = sev
        self._inject_onset_offset_h = off_h
        self._inject_seed = int(seed) if seed is not None else None
        self._cum_load_damage = 0.0
        self._start_tick = self._tick
        self._trip = None
        self._scheduled_repairs.clear()
        self._scenario_elapsed_min = 0
        self._last_target_aiml = str(self._scenario_catalog[name].get("expected_component") or "bearing")
        self._last_fc_aiml = {}
        if self._inject_seed is not None:
            self._rng = random.Random(self._inject_seed)
            self._np_rng = np.random.default_rng(self._inject_seed)
        self._fault_scale = self._np_rng.uniform(0.85, 1.15, 4)
        self.aiml.reset()
        self._ingest_warmup_batch()
        spec = self._scenario_catalog[name]
        disruption = spec.get("disruption")
        if disruption and disruption.get("kind") == "stuck":
            self._held_stuck = vib_prev if vib_prev is not None else self._last_telemetry.get("vibration_mm_s")
        else:
            self._held_stuck = None
        self._tick += 1
        self._current = self._run_sim_step(record_truth=True)
        return self._current

    def get_component_health(self, component: Optional[str] = None) -> float:
        cur = getattr(self, "_current", None) or {}
        if component:
            target = _AIML_TO_BACKEND_COMP.get(component, component)
            for c in cur.get("components", []):
                if c.get("id") in (component, target):
                    return float(c.get("health", cur.get("health_score", 1.0)))
        return float(cur.get("health_score", 1.0))

    def schedule_repair(
        self,
        component: str,
        action: str,
        delay_hours: float,
        work_order_id: int,
    ) -> dict[str, Any]:
        cur_h = round(float(self._scenario_elapsed_min) / 60.0, 3)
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
                "scheduled_for_h": cur_h,
                "before_health": before_h,
                "after_health": after_h,
                "tick": self._tick,
                "twin_hour": cur_h,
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
        self._scenario = "normal_operation"
        self._held_stuck = None
        self._trip = None
        self._inject_severity = 1.0
        self._inject_onset_offset_h = 0.0
        self._cum_load_damage = 0.0
        self._scenario_elapsed_min = 0
        self._last_target_aiml = "bearing"
        self._last_fc_aiml = {}
        self.aiml.reset()
        self._ingest_warmup_batch()
        if not advance_tick:
            self._tick += 1
        state = self._run_sim_step(record_truth=False)
        after_h = float(state.get("health_score", 1.0))
        cur_h = round(float(self._scenario_elapsed_min) / 60.0, 3)
        ev = {
            "work_order_id": item["work_order_id"],
            "episode": self._episode,
            "component": item.get("component"),
            "action": item.get("action"),
            "before_health": round(before_h, 4),
            "after_health": round(after_h, 4),
            "twin_hour": cur_h,
            "tick": self._tick,
        }
        state["repair_event"] = ev
        self._current = state
        if self._history:
            self._history[-1] = state
        self._executed_repairs.append(ev)
        return state

    def step(self) -> dict[str, Any]:
        self._tick += 1
        cur_h = (float(self._scenario_elapsed_min) + float(self.samples_per_tick)) / 60.0
        due = [r for r in self._scheduled_repairs if cur_h >= float(r["execute_at_h"])]
        if due:
            self._scheduled_repairs = [r for r in self._scheduled_repairs if cur_h < float(r["execute_at_h"])]
            return self._apply_component_repair(due[-1], advance_tick=True)
        if self._trip is not None:
            self._ts_cursor += timedelta(seconds=60 * self.samples_per_tick)
            self._scenario_elapsed_min += self.samples_per_tick
            # Pump has tripped: nothing runs any more, only temperatures decay.
            stopped = stopped_state(self._current, tick=self._tick, scenario=self._scenario, trip=self._trip)
            stopped["twin_clock"] = self._ts_cursor.isoformat()
            stopped["twin_time"] = self._twin_time_dict()
            stopped["speed"] = self._speed
            stopped["health_index"] = 0.0
            self._current_v2 = self._trip_v2_state(self._current_v2, tick=self._tick, scenario=self._scenario, trip=stopped["trip"])
            self._current = stopped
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

        # Never fabricate uninstrumented sensors; pass absent channels as None so quality flags record them as missing.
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
            "motor_temp": reading.get("motor_temp_c"),
            "seal_leakage": reading.get("seal_leakage_ml_min"),
        }
        self._current = self._process_aiml_batch([row], scenario="external_feed", load_pct=load_pct, amb=amb, speed_rpm=speed_rpm)
        return self._current

    def _next_ts(self) -> str:
        self._ts_cursor += timedelta(seconds=60)
        return self._ts_cursor.isoformat()

    def _run_sim_step(self, *, record_truth: bool) -> dict[str, Any]:
        sc = self._scenario
        spec = self._scenario_catalog.get(sc, {})
        n = self.samples_per_tick
        t_h = (self._scenario_elapsed_min + np.arange(1, n + 1, dtype=float)) / 60.0
        phase_h = t_h + self.warmup_h
        self._scenario_elapsed_min += n

        load_mean = float(spec.get("load_mean", 0.75))
        load_amp = float(spec.get("load_amp", 0.30))
        amb_mean = float(spec.get("ambient_mean", 28.0))
        amb_amp = float(spec.get("ambient_amp", 8.0))

        if sc == "high_load_normal":
            load_pu = np.clip(0.95 + 0.04 * self._np_rng.normal(0.0, 0.5, n), 0.85, 1.08)
        else:
            load_pu = np.clip(
                load_mean + load_amp * np.sin(2.0 * np.pi * phase_h / 24.0) + self._np_rng.normal(0.0, 0.03, n),
                0.2,
                1.45,
            )
        amb = amb_mean + amb_amp * np.sin(2.0 * np.pi * (phase_h - 3.0) / 24.0) + self._np_rng.normal(0.0, 0.3, n)

        signals = self._pump_steady(load_pu, amb, self._np_rng)

        active_faults: list[str] = list(spec.get("faults") or [])
        if not active_faults and sc in ALL_FAULTS:
            active_faults = [sc]
        has_fault = len(active_faults) > 0
        shape = str(spec.get("shape", "power"))
        eff_onset_h = max(0.0, self.fault_onset_h + self._inject_onset_offset_h)
        eff_fail_h = eff_onset_h + max(4.0, self.episode_fail_h - self.fault_onset_h)

        progress = 0.0
        dmg = np.zeros(n, dtype=float)
        if has_fault:
            if shape == "load_driven":
                dt_h = 1.0 / 60.0
                base_rate = 1.0 / max(1e-6, eff_fail_h - eff_onset_h)
                accel = (load_pu / 0.7) ** 3.0 * np.maximum(0.1, 1.0 + 0.02 * (amb - 28.0))
                inc = np.where(t_h >= eff_onset_h, base_rate * accel * dt_h, 0.0)
                raw_dmg = np.clip(self._cum_load_damage + np.cumsum(inc), 0.0, 1.2)
                self._cum_load_damage = float(raw_dmg[-1])
            else:
                raw_dmg = self._degradation_curve(
                    t_h,
                    onset_h=eff_onset_h,
                    fail_h=eff_fail_h,
                    shape=shape,
                    exponent=1.4,
                )
            dmg = raw_dmg * float(self._inject_severity)
            raw_prog = _clamp((t_h[-1] - eff_onset_h) / max(1e-6, eff_fail_h - eff_onset_h), 0.0, 1.0)
            progress = float(raw_prog * float(self._inject_severity))
            scale_rng = _EpisodeScaleRng(self._np_rng, self._fault_scale)
            for fm in active_faults:
                signals = self._apply_fault(signals, fm, dmg, scale_rng)
                if fm in CASCADE_EFFECTS:
                    effects = CASCADE_EFFECTS.get(fm)
                    if effects:
                        c_arr = np.array([
                            cascade_strength(
                                float(_clamp((ti - eff_onset_h) / max(1e-6, eff_fail_h - eff_onset_h), 0.0, 1.0)) * float(self._inject_severity)
                            )
                            for ti in t_h
                        ])
                        for sig, delta in effects.get("add", {}).items():
                            if sig in signals:
                                signals[sig] = signals[sig] + delta * c_arr
                        for sig, amp in effects.get("erratic", {}).items():
                            if sig in signals:
                                signals[sig] = signals[sig] + amp * c_arr * self._np_rng.normal(0.0, 1.0, size=n)

        disruption = spec.get("disruption")
        if disruption:
            kind = str(disruption.get("kind", ""))
            sig = str(disruption.get("signal", "bearing_temp"))
            if sig in signals:
                if kind == "stuck":
                    prev_v = self._held_stuck if self._held_stuck is not None else float(signals[sig][0])
                    self._held_stuck = prev_v
                    signals[sig][:] = prev_v
                elif kind == "dropout":
                    signals[sig][:] = np.nan
                elif kind == "drift":
                    signals[sig] = signals[sig] + 0.4 * float(self._inject_severity) * t_h

        rows: list[dict[str, Any]] = []
        for i in range(n):
            row: dict[str, Any] = {
                "timestamp": self._next_ts(),
                "load": float(load_pu[i]),
                "ambient_temp": float(amb[i]),
            }
            for k, arr in signals.items():
                v = float(arr[i])
                row[k] = None if np.isnan(v) else v
            rows.append(row)

        load_pct = float(load_pu[-1] * 100.0)
        amb_last = float(amb[-1])
        speed_rpm = float(signals["rpm"][-1])

        state = self._process_aiml_batch(
            rows,
            scenario=sc,
            load_pct=load_pct,
            amb=amb_last,
            speed_rpm=speed_rpm,
        )

        trip_fault = sc if sc in ALL_FAULTS else (active_faults[0] if active_faults else sc)
        tripped_now = should_trip(trip_fault, progress, components=state["components"])

        elapsed_h = float(t_h[-1])
        fc_degrading = bool(
            self._last_fc_aiml.get("status") == "degrading"
            and self._last_fc_aiml.get("rul_h") is not None
        )
        if record_truth:
            active_fault_episode = has_fault and self._inject_severity > 0.0
            truth_rul = max(0.0, eff_fail_h - elapsed_h) if active_fault_episode else None
            detected = bool(
                (state["diagnosis"] is not None and not state["diagnosis"]["sensor_fault"])
                or any(c["status"] != "normal" for c in state["components"])
            )
            self.truth.add(
                tick=state["tick"],
                episode=self._episode,
                scenario=sc,
                truth_rul=truth_rul,
                progress=progress,
                fault_active=active_fault_episode and float(dmg[-1]) > 0.05,
                pred=state["rul_hours"],
                detected=detected,
                warned=any(c["status"] != "normal" for c in state["components"]) or (state["diagnosis"] is not None and not state["diagnosis"]["sensor_fault"]),
                has_rul=active_fault_episode and fc_degrading and (not tripped_now) and elapsed_h < eff_fail_h and truth_rul is not None,
                twin_hours=elapsed_h,
            )
            if active_fault_episode and (float(dmg[-1]) >= 1.0 or (shape == "load_driven" and tripped_now)):
                self.truth.mark_failed(self._episode, elapsed_h)
        if tripped_now:
            self._trip = trip_info(trip_fault, self._tick)
            state = stopped_state(state, tick=self._tick, scenario=sc, trip=self._trip)
            state["twin_clock"] = self._ts_cursor.isoformat()
            state["twin_time"] = self._twin_time_dict()
            state["speed"] = self._speed
            state["health_index"] = 0.0
            self._current_v2 = self._trip_v2_state(self._current_v2, tick=self._tick, scenario=sc, trip=state["trip"])
            if self._history:
                self._history[-1] = state  # replace this tick's running snapshot
        return state

    def _trip_v2_state(
        self,
        prev_v2: dict[str, Any],
        *,
        tick: int,
        scenario: str,
        trip: dict[str, Any],
    ) -> dict[str, Any]:
        dead_groups = set(trip.get("component") and [trip["component"]] or [])
        from .pump_trip import TRIPPABLE

        dead_sub = set(TRIPPABLE.get(scenario, {}).get("dead", dead_groups))
        dead_aiml = {c for b in dead_sub for c in _COMP_GROUPS.get(b, ())}
        comps_out = []
        for c in prev_v2.get("components", []):
            if c["id"] in dead_aiml:
                comps_out.append({
                    **c,
                    "health": 0.0,
                    "index": 1.0,
                    "alert": True,
                    "rul": {"p10": 0.0, "p50": 0.0, "p90": 0.0, "reason": "tripped"},
                })
            else:
                comps_out.append(dict(c))
        return {
            **prev_v2,
            "tick": tick,
            "scenario": scenario,
            "status": "critical",
            "status_reason": "tripped",
            "pump_state": "tripped",
            "trip": trip,
            "twin_time": self._twin_time_dict(),
            "speed": self._speed,
            "components": comps_out,
        }

    def _v2_to_v1(
        self,
        v2: dict[str, Any],
        *,
        prior_rul: Optional[float],
        fc_aiml: dict[str, Any],
        target_aiml: str,
        now_ms: int,
    ) -> dict[str, Any]:
        """Project native 9-signal / 9-component v2 state down to legacy v1 UI shape."""
        sig_map = {s["id"]: s for s in v2["signals"]}
        comp_map = {c["id"]: c for c in v2["components"]}
        ctx = v2.get("context") or {}

        measured = {
            b_sig: (None if sig_map.get(a_sig, {}).get("measured") is None else round(float(sig_map[a_sig]["measured"]), 3))
            for b_sig, a_sig in _SENSOR_TO_AIML.items()
        }
        measured_extra = {
            b_sig: (None if sig_map.get(a_sig, {}).get("measured") is None else round(float(sig_map[a_sig]["measured"]), 3))
            for b_sig, a_sig in _EXTRA_SENSOR_TO_AIML.items()
        }
        expected = {
            b_sig: round(float(sig_map[a_sig]["expected"]), 3)
            for b_sig, a_sig in _SENSOR_TO_AIML.items()
            if sig_map.get(a_sig, {}).get("expected") is not None
        }
        expected_extra = {
            b_sig: round(float(sig_map[a_sig]["expected"]), 3)
            for b_sig, a_sig in _EXTRA_SENSOR_TO_AIML.items()
            if sig_map.get(a_sig, {}).get("expected") is not None
        }
        quality = {
            b_sig: _QUALITY_MAP.get(sig_map.get(a_sig, {}).get("quality", "ok"), "ok")
            for b_sig, a_sig in _SENSOR_TO_AIML.items()
        }
        quality_extra = {
            b_sig: _EXTRA_QUALITY_MAP.get(sig_map.get(a_sig, {}).get("quality", "ok"), "ok")
            for b_sig, a_sig in _EXTRA_SENSOR_TO_AIML.items()
        }

        dx_v2 = v2.get("diagnosis")
        verdict = dx_v2.get("verdict") if dx_v2 else None
        faulty_set = set(dx_v2.get("faulty_sensors", [])) if dx_v2 else set()

        components: list[dict[str, Any]] = []
        comp_risks: list[float] = []
        comp_anomalies: list[float] = []
        for bid, bname in _BACKEND_COMP_META:
            group = _COMP_GROUPS[bid]
            sub = [comp_map[c] for c in group if c in comp_map]
            worst_idx = max((float(s["index"]) for s in sub), default=0.0)
            worst_z = max((float(s["z"]) for s in sub), default=0.0)
            any_alert = any(bool(s["alert"]) for s in sub)
            group_roles = [str(s.get("role", "healthy")) for s in sub]
            group_role = "primary" if "primary" in group_roles else ("secondary" if "secondary" in group_roles else "healthy")
            group_reason = next(
                (str(s["role_reason"]) for s in sub if s.get("role") == group_role and s.get("role_reason")),
                None,
            )
            group_sigs = {
                sig
                for c in group
                for sig in (self.profile.get("components", {}).get(c, {}).get("signals", []))
            }
            if verdict == "sensor" and (group_sigs & faulty_set) and not any_alert:
                h = _clamp(1.0 - min(worst_idx, 1.0), 0.0, 1.0)
                r = 0.0
                st = "normal"
                group_role = "healthy"
            else:
                h = _clamp(1.0 - min(worst_idx, 1.0), 0.0, 1.0)
                r = _clamp(1.0 - h, 0.0, 1.0)
                st = "critical" if r >= self.thr["critical_risk"] else ("warning" if (r >= self.thr["warning_risk"] or any_alert) else "normal")
            components.append({
                "id": bid,
                "name": bname,
                "health": round(h, 3),
                "status": st,
                "risk": round(r, 3),
                "role": group_role,
                "role_reason": group_reason,
            })
            comp_risks.append(r)
            comp_anomalies.append(worst_z)

        risk = _clamp(max(comp_risks, default=0.0), 0.0, 1.0)
        health_score = _clamp(min(c["health"] for c in components), 0.0, 1.0)
        health_index = round(health_score, 3)
        anomaly_norm = _clamp(max(comp_anomalies, default=0.0) / 10.0, 0.0, 1.0)

        any_asset_alert = any(c["alert"] for c in v2["components"]) or any(c["status"] != "normal" for c in components)
        diagnosis = None
        if dx_v2 and verdict == "sensor":
            lbl_sens = _AIML_TO_SENSOR.get(dx_v2["faulty_sensors"][0], dx_v2["faulty_sensors"][0]) if dx_v2.get("faulty_sensors") else "sensor"
            faulty_z = max(
                (abs(float(sig_map[s]["z"])) for s in dx_v2.get("faulty_sensors", []) if sig_map.get(s, {}).get("z") is not None),
                default=0.0,
            )
            missing_frac = sum(
                1 for s in dx_v2.get("faulty_sensors", []) if sig_map.get(s, {}).get("quality") in ("missing", "out_of_range")
            ) / max(len(dx_v2.get("faulty_sensors", [])), 1)
            sf_conf = _clamp(0.45 + 0.04 * faulty_z + 0.25 * missing_frac + 0.05 * len(dx_v2.get("faulty_sensors", [])), 0.15, 0.99)
            diagnosis = {
                "component": None,
                "failure_mode": "sensor_fault",
                "label": f"Sensor fault: {lbl_sens}",
                "confidence": round(sf_conf, 4),
                "sensor_fault": True,
                "evidence": list(dx_v2.get("reasons", []))[:4],
            }
        elif dx_v2 and verdict == "asset" and (any_asset_alert or bool(dx_v2.get("top3"))):
            top1 = (dx_v2.get("top3") or [None])[0]
            src_aiml = (top1["component"] if top1 and top1.get("component") else None) or target_aiml
            b_comp = _AIML_TO_BACKEND_COMP.get(str(src_aiml), "bearings")
            fm_mode = str(top1["mode"]) if (top1 and top1.get("mode")) else "degradation"
            if top1 and top1.get("probability") is not None:
                conf = float(top1["probability"])
            else:
                src_z = float((comp_map.get(str(src_aiml)) or {}).get("z", 0.0))
                conf = _clamp(src_z / 12.0, 0.05, 0.99)
            label = ALL_FAULTS.get(fm_mode, {}).get("label", fm_mode.replace("_", " ").title())
            mapped_chain: list[str] = []
            for item in (dx_v2.get("causal_path") or [src_aiml]):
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
                "confidence": round(_clamp(conf, 0.0, 1.0), 4),
                "sensor_fault": False,
                "evidence": list(dx_v2.get("reasons", []))[:4],
                "causal_chain": mapped_chain,
                "primary_components": list(dx_v2.get("primary_components") or ([src_aiml] if src_aiml else [])),
                "secondary_components": list(dx_v2.get("secondary_components") or []),
                "primary_faults": list(dx_v2.get("primary_faults") or []),
            }

        status = "normal"
        status_reason = str(v2.get("status_reason") or "normal")
        if risk >= self.thr["critical_risk"] or any(c["status"] == "critical" for c in components):
            status = "critical"
            status_reason = str((diagnosis or {}).get("failure_mode") or "critical_degradation")
        elif risk >= self.thr["warning_risk"] or any(c["status"] == "warning" for c in components) or (diagnosis and not diagnosis["sensor_fault"]):
            status = "warning"
            status_reason = str((diagnosis or {}).get("failure_mode") or "degradation_warning")
        if verdict == "sensor" and not any(c["status"] != "normal" for c in components):
            status = "warning"
            status_reason = "sensor fault"

        r24 = v2["risk_24h"]
        risk_24h: Optional[float] = r24["p"] if r24["calibrated"] else None
        rul_raw = (comp_map.get(target_aiml) or {}).get("rul") or {"p10": None, "p50": None, "p90": None, "reason": "no_trend"}
        rul_display_mode = str(rul_raw.get("display_mode") or fc_aiml.get("rul_display_mode") or ("point" if rul_raw.get("p50") is not None else "no_trend"))
        rul_reliable = rul_raw.get("reliable") if rul_raw.get("reliable") is not None else fc_aiml.get("rul_reliable", True)
        rul_ooe = rul_raw.get("out_of_envelope_score") if rul_raw.get("out_of_envelope_score") is not None else fc_aiml.get("out_of_envelope_score")
        rul_widen = rul_raw.get("widening_factor") if rul_raw.get("widening_factor") is not None else fc_aiml.get("widening_factor")
        rul_rate = rul_raw.get("rate_per_h") if rul_raw.get("rate_per_h") is not None else fc_aiml.get("rate_per_h")
        rul_env_bd = rul_raw.get("envelope_breakdown") or fc_aiml.get("envelope_breakdown")
        if rul_raw["p50"] is not None:
            p50 = round(float(rul_raw["p50"]), 1)
            p10 = round(float(rul_raw["p10"]) if rul_raw["p10"] is not None else p50 * 0.75, 1)
            p25_raw = fc_aiml.get("rul_p25_h")
            p25 = round(float(p25_raw) if p25_raw is not None else (0.65 * p50 + 0.35 * p10), 1)
            p90 = round(float(rul_raw["p90"]) if rul_raw["p90"] is not None else p50 * 1.35, 1)
            rul_hours: dict[str, Optional[float]] = {"p10": round(min(p10, p50), 1), "p50": p50, "p90": round(max(p90, p50), 1)}
            rul_p25_h: Optional[float] = round(min(p50, max(float(rul_hours["p10"]), p25)), 1)
            rul_reason = str(rul_raw.get("reason") or "degrading")
            if r24["p"] is not None:
                risk = _clamp(max(risk, float(r24["p"])), 0.0, 1.0)
        elif rul_display_mode == "lower_bound" and rul_raw.get("p10") is not None:
            rul_hours = {"p10": round(float(rul_raw["p10"]), 1), "p50": None, "p90": None}
            rul_p25_h = None
            rul_reason = str(rul_raw.get("reason") or "beyond_training_range")
        else:
            rul_hours = {"p10": None, "p50": None, "p90": None}
            rul_p25_h = None
            rul_reason = str(rul_raw.get("reason") or ("healthy" if health_index >= 0.85 else "no_trend"))

        alerts: list[dict[str, Any]] = []
        if diagnosis:
            lvl = "critical" if status == "critical" else "warning"
            if diagnosis["sensor_fault"]:
                alerts.append({
                    "id": f"{diagnosis['failure_mode']}-{self._tick}",
                    "level": "warning",
                    "role": "sensor",
                    "component": None,
                    "message": diagnosis["label"],
                    "ts": now_ms,
                })
            else:
                pf_list = list((dx_v2 or {}).get("primary_faults") or [])
                if pf_list:
                    for pf in pf_list:
                        pmode = str(pf.get("mode") or diagnosis["failure_mode"])
                        pcomp = str(pf.get("component") or diagnosis["component"] or "pump")
                        plabel = ALL_FAULTS.get(pmode, {}).get("label", pmode.replace("_", " ").title())
                        alerts.append({
                            "id": f"primary-{pmode}-{pcomp}",
                            "level": lvl,
                            "role": "primary",
                            "component": pcomp,
                            "message": f"{plabel} developing in {pcomp.replace('_', ' ')}",
                            "ts": now_ms,
                        })
                else:
                    alerts.append({
                        "id": f"primary-{diagnosis['failure_mode']}-{diagnosis['component']}",
                        "level": lvl,
                        "role": "primary",
                        "component": diagnosis["component"],
                        "message": f"{diagnosis['label']} developing in {diagnosis['component']}",
                        "ts": now_ms,
                    })

                for sec_id in (dx_v2 or {}).get("secondary_components") or []:
                    sec_c = comp_map.get(sec_id, {})
                    sec_reason = sec_c.get("role_reason") or "Possibly affected (shared signals / dependency)"
                    alerts.append({
                        "id": f"secondary-{sec_id}",
                        "level": "muted",
                        "role": "secondary",
                        "component": sec_id,
                        "message": f"{sec_id.replace('_', ' ')} — {sec_reason}",
                        "ts": now_ms,
                    })

        load_pct_v1 = round(float(ctx["load"]) * 100.0, 1) if ctx.get("load") is not None else None
        amb_v1 = round(float(ctx["ambient"]), 1) if ctx.get("ambient") is not None else None
        rpm_v1 = round(float(sig_map["rpm"]["measured"]), 1) if sig_map.get("rpm", {}).get("measured") is not None else None
        info = self.engine_info()
        return {
            "ts": now_ms,
            "tick": v2["tick"],
            "twin_clock": v2["twin_time"]["iso"],
            "twin_time": v2["twin_time"],
            "calibrated": bool(v2.get("calibrated", False)),
            "calibration": v2.get("calibration"),
            "outside_calibrated_envelope": bool(v2.get("outside_calibrated_envelope", False)),
            "envelope_warnings": list(v2.get("envelope_warnings") or []),
            "engine_mode": info["engine_mode"],
            "is_fallback": info["is_fallback"],
            "forecaster_loaded": info["forecaster_loaded"],
            "model_versions": info["model_versions"],
            "scenario": v2["scenario"],
            "status": status,
            "status_reason": status_reason,
            "health_score": round(health_score, 3),
            "health_index": health_index,
            "anomaly_score": round(anomaly_norm, 3),
            "risk": round(risk, 3),
            "risk_24h": risk_24h,
            "rul_hours": rul_hours,
            "rul_p25_h": rul_p25_h,
            "rul_reason": rul_reason,
            "rul_display_mode": rul_display_mode,
            "rul_reliable": bool(rul_reliable) if rul_reliable is not None else None,
            "out_of_envelope_score": round(float(rul_ooe), 3) if rul_ooe is not None else None,
            "rul_widening_factor": round(float(rul_widen), 3) if rul_widen is not None else None,
            "rul_rate_per_h": round(float(rul_rate), 5) if rul_rate is not None else None,
            "rul_envelope_breakdown": rul_env_bd,
            "prior_rul": prior_rul,
            "telemetry": {
                **measured,
                **measured_extra,
                "speed_rpm": rpm_v1,
                "ambient_temp_c": amb_v1,
                "load_pct": load_pct_v1,
            },
            "expected": expected,
            "quality": quality,
            "expected_extra": expected_extra,
            "quality_extra": quality_extra,
            "components": components,
            "diagnosis": diagnosis,
            "alerts": alerts,
            "cycle_ms": v2["cycle_ms"],
            "playing": v2["playing"],
            "speed": v2["speed"],
            "pump_state": v2["pump_state"],
            "trip": v2["trip"],
        }

    def _process_aiml_batch(
        self,
        rows: list[dict[str, Any]],
        *,
        scenario: str,
        load_pct: float,
        amb: float,
        speed_rpm: float,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        snap = self.aiml.ingest(rows)
        raw_flags = self.aiml.latest_flags or {}
        aiml_comps = snap.get("components", {})
        aiml_sigs = snap.get("signals", {})
        dx_raw = self.aiml.latest_diagnosis or {}

        if (
            scenario == "external_feed"
            and dx_raw.get("status") == "sensor_fault"
            and dx_raw.get("faulty_sensors")
            and set(dx_raw["faulty_sensors"]) <= set(_EXTRA_SENSOR_TO_AIML.values())
        ):
            # Missing optional auxiliary channels in external feed must not mask core-sensor health/faults.
            present_flags = {
                k: v
                for k, v in raw_flags.items()
                if not (k in _EXTRA_SENSOR_TO_AIML.values() and v == "missing")
            }
            buf_tail = self.aiml.buffer.tail(60)
            exp_tail = self.aiml.baseline.expected(buf_tail)
            resid_tail = buf_tail[self.aiml.baseline.signals] - exp_tail
            z_std_ext = self._trailing_z_std(resid_tail, self.aiml.baseline.sigma)
            active_ext = [c for c, s in aiml_comps.items() if s.get("alert")]
            dx_raw = self._diagnose_fault(
                active_components=active_ext,
                signed_z=self.aiml.latest_signed_z,
                profile=self.aiml.profile,
                quality_flags=present_flags,
                classifier=self.aiml.fault_classifier,
                z_std=z_std_ext,
            )
            self.aiml.latest_diagnosis = dx_raw

        fc_model = getattr(self.aiml, "rul_forecaster", None)
        cal_obj = getattr(fc_model, "risk_calibrator", None) if fc_model is not None else None
        calibrator_loaded = bool(
            fc_model is not None
            and getattr(fc_model, "is_fitted", False)
            and cal_obj is not None
            and getattr(cal_obj, "is_fitted", False)
        )

        # Build v2 pass-through state directly from engine output (zero defaults/synthesis).
        signals_v2: list[dict[str, Any]] = []
        signed_z_map = self.aiml.latest_signed_z or {}
        for sig_id in self.aiml.baseline.signals:
            s_raw = aiml_sigs.get(sig_id, {})
            meas = s_raw.get("value")
            exp_v = s_raw.get("expected")
            res_v = round(float(meas) - float(exp_v), 4) if (meas is not None and exp_v is not None) else None
            z_raw = signed_z_map.get(sig_id)
            z_v = None if (z_raw is None or math.isnan(float(z_raw))) else float(z_raw)
            signals_v2.append({
                "id": sig_id,
                "measured": meas,
                "expected": exp_v,
                "residual": res_v,
                "z": z_v,
                "quality": str(s_raw.get("quality", raw_flags.get(sig_id, "missing"))),
            })

        comp_forecasts: dict[str, dict[str, Any]] = {}
        components_v2: list[dict[str, Any]] = []
        for comp_id in self.profile["components"]:
            c_raw = aiml_comps.get(comp_id, {})
            if fc_model is not None and calibrator_loaded:
                fc_c = self.aiml.forecast(comp_id)
            else:
                fc_c = self._trend_forecast(
                    self.aiml.index[comp_id],
                    self.aiml.profile,
                    forecaster=None,
                    use_pretrained=False,
                )
            comp_forecasts[comp_id] = fc_c
            components_v2.append({
                "id": comp_id,
                "health": float(c_raw["health"]),
                "index": float(c_raw["index"]),
                "z": float(c_raw["anomaly_score"]),
                "alert": bool(c_raw["alert"]),
                "role": str(c_raw.get("role") or "healthy"),
                "role_reason": c_raw.get("role_reason"),
                "data_quality": str(c_raw["data_quality"]),
                "rul": {
                    "p10": fc_c.get("rul_low_h"),
                    "p50": fc_c.get("rul_h"),
                    "p90": fc_c.get("rul_high_h"),
                    "reason": fc_c.get("reason"),
                    "display_mode": fc_c.get("rul_display_mode"),
                    "reliable": fc_c.get("rul_reliable"),
                    "out_of_envelope_score": fc_c.get("out_of_envelope_score"),
                    "widening_factor": fc_c.get("widening_factor"),
                    "rate_per_h": fc_c.get("rate_per_h"),
                    "envelope_breakdown": fc_c.get("envelope_breakdown"),
                },
            })

        dx_status = dx_raw.get("status", "normal")
        any_comp_alert = any(c["alert"] for c in components_v2)
        diagnosis_v2: Optional[dict[str, Any]] = None
        if dx_status == "sensor_fault" or (dx_status == "alert" and (any_comp_alert or bool(dx_raw.get("hysteresis_held")))):
            chains = dx_raw.get("propagation_chains") or []
            if chains:
                causal_path = list(chains[0])
            elif dx_raw.get("upstream_roots"):
                causal_path = list(dx_raw["upstream_roots"])
            elif dx_raw.get("likely_source"):
                causal_path = [str(dx_raw["likely_source"])]
            else:
                causal_path = []
            top3 = [
                {
                    "mode": str(c["failure_mode"]),
                    "component": c.get("likely_component"),
                    "probability": c.get("ml_probability", c.get("confidence")),
                }
                for c in (dx_raw.get("failure_candidates") or [])[:3]
            ]
            if not top3 and dx_status == "alert" and dx_raw.get("likely_failure_mode"):
                top3 = [
                    {
                        "mode": str(dx_raw["likely_failure_mode"]),
                        "component": dx_raw.get("likely_source"),
                        "probability": dx_raw.get("confidence"),
                    }
                ]
            primary_faults_v2 = [
                {
                    "mode": str(pf["mode"]),
                    "component": pf.get("component"),
                    "probability": pf.get("confidence"),
                }
                for pf in (dx_raw.get("primary_faults") or [])
            ]
            diagnosis_v2 = {
                "top3": top3,
                "verdict": "sensor" if dx_status == "sensor_fault" else "asset",
                "causal_path": causal_path,
                "primary_components": list(dx_raw.get("primary_components") or []),
                "secondary_components": list(dx_raw.get("secondary_components") or []),
                "primary_faults": primary_faults_v2,
                "faulty_sensors": list(dx_raw.get("faulty_sensors", [])),
                "reasons": list(dx_raw.get("reasons", [])),
            }

        target_aiml = str(dx_raw.get("likely_source") or "bearing")
        fc_aiml = comp_forecasts.get(target_aiml) or comp_forecasts.get("bearing") or {}
        self._last_target_aiml = target_aiml
        self._last_fc_aiml = fc_aiml

        fc_risk = fc_aiml.get("risk_in_horizon")
        risk_24h_v2 = {
            "p": round(_clamp(float(fc_risk), 0.0, 1.0), 4) if fc_risk is not None else None,
            "lo": fc_aiml.get("risk_low_in_horizon"),
            "hi": fc_aiml.get("risk_high_in_horizon"),
            "calibrated": bool(calibrator_loaded and fc_risk is not None),
        }

        cycle_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        v2: dict[str, Any] = {
            "schema_version": "2.0",
            "asset_id": str(snap.get("asset_id", self.profile["asset_id"])),
            "tick": self._tick,
            "scenario": scenario,
            "status": str(snap.get("status", "normal")),
            "status_reason": str(snap.get("status_reason", "normal")),
            "pump_state": "running",
            "trip": None,
            "twin_time": self._twin_time_dict(),
            "speed": self._speed,
            "playing": True,
            "cycle_ms": cycle_ms,
            "context": {
                "load": snap.get("load"),
                "ambient": snap.get("ambient"),
            },
            "components": components_v2,
            "signals": signals_v2,
            "diagnosis": diagnosis_v2,
            "risk_24h": risk_24h_v2,
            "calibrated": bool(snap.get("calibrated", False)),
            "calibration": snap.get("calibration") or self.aiml.calibration_status(),
            "outside_calibrated_envelope": bool(snap.get("outside_calibrated_envelope", False)),
            "envelope_warnings": list(snap.get("envelope_warnings") or []),
        }
        self._current_v2 = v2

        # Run the 4 AI/ML intelligent agents (Diagnosis, Prediction, Simulation, Maintenance)
        adv_rec = self._recommend_fn(
            target_aiml,
            snap,
            fc_aiml,
            self.aiml.profile,
            self.aiml.history,
            failure_mode=dx_raw.get("likely_failure_mode"),
        )
        self.agent_service.run_cycle(
            snapshot=snap,
            diagnosis=dx_raw,
            forecast=fc_aiml,
            recommendation=adv_rec,
        )

        now_ms = int(time.time() * 1000)
        state = self._v2_to_v1(
            v2,
            prior_rul=fc_aiml.get("prior_rul"),
            fc_aiml=fc_aiml,
            target_aiml=target_aiml,
            now_ms=now_ms,
        )
        self._last_telemetry = {k: v for k, v in state["telemetry"].items() if k in _SENSOR_TO_AIML and v is not None}
        self._history.append(state)
        return state

    def recommendation(self) -> dict[str, Any]:
        from twinforge.decide import DEFAULT_SAFETY_MARGIN_H, resolve_action_and_deadline  # type: ignore

        s = self._current
        if s.get("pump_state") == "tripped" and s.get("trip"):
            return tripped_recommendation(s, self.costs["failure_usd"])
        dx = s["diagnosis"]
        comp = dx["component"] if dx and not dx["sensor_fault"] else None
        is_sensor_fault = bool(dx and dx["sensor_fault"])
        sensor = dx["label"].split("Sensor fault: ")[-1] if is_sensor_fault else None
        if is_sensor_fault:
            resolved = resolve_action_and_deadline(
                component_status="sensor_fault",
                rul_low_h=None,
                failure_risk=0.0,
                optimal_repair_at_h=None,
                component=comp or "pump",
                safety_margin_h=float(self.costs.get("safety_margin_h", DEFAULT_SAFETY_MARGIN_H)),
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
                "explanation": [f"Diagnosis: {dx['label']}", *dx["evidence"]],
                "cost_if_ignored_usd": 0,
                "act_by_hours": resolved["deadline_hours"],
            }
        target = comp or "pump"

        # Invoke AI/ML cost/downtime timing optimizer (`src/twinforge/decide/optimizer.py`).
        target_aiml = str((self.aiml.latest_diagnosis or {}).get("likely_source") or "bearing")
        cur_idx = 0.0
        rate_per_h = 0.0
        try:
            snap_aiml = self.aiml.state.snapshot()
            cur_idx = float((snap_aiml.get("components", {}).get(target_aiml) or {}).get("index", 0.0))
            if self._last_target_aiml == target_aiml and self._last_fc_aiml:
                rate_per_h = max(0.0, float(self._last_fc_aiml.get("rate_per_h") or 0.0))
            else:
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
            rul_h=s["rul_hours"].get("p50"),
            rul_low_h=s["rul_hours"].get("p10"),
            rul_high_h=s["rul_hours"].get("p90"),
            risk_in_horizon=s.get("risk"),
            rul_reason=s.get("rul_reason"),
        )
        opt_h = int(opt["optimal_repair_at_h"]) if opt.get("optimal_repair_at_h") is not None else None
        exp_cost = int(round(float(opt["expected_cost"]))) if opt.get("expected_cost") is not None else None
        dt_avoided = float(opt["downtime_avoided_h"]) if opt.get("downtime_avoided_h") is not None else None

        rul_p10 = s["rul_hours"].get("p10")
        rul_p50 = s["rul_hours"].get("p50")
        resolved = resolve_action_and_deadline(
            component_status=s["status"],
            rul_low_h=rul_p10,
            failure_risk=s.get("risk"),
            optimal_repair_at_h=opt_h,
            component=target,
            safety_margin_h=float(self.costs.get("safety_margin_h", DEFAULT_SAFETY_MARGIN_H)),
            warning_risk=self.thr["warning_risk"],
            critical_risk=self.thr["critical_risk"],
        )
        action = resolved["action"]
        act_by_h = resolved["deadline_hours"]

        rul_reason = s.get("rul_reason") or "no_trend"
        if rul_p50 is not None:
            rul_line = f"Estimated RUL {rul_p50} h (P10 {rul_p10}, P90 {s['rul_hours']['p90']})"
        elif rul_reason == "not_reliable":
            ooe_s = s.get("out_of_envelope_score")
            rul_line = f"RUL not reliable (out-of-envelope score {ooe_s})" if ooe_s is not None else "RUL not reliable"
        elif s.get("rul_display_mode") == "lower_bound" and rul_p10 is not None:
            rul_line = f"RUL >= {rul_p10} h (lower bound; horizon beyond training range)"
        elif s.get("rul_display_mode") == "trend":
            rul_line = f"Horizon beyond training range (trend +{round(float(s.get('rul_rate_per_h') or 0.0)*100, 2)}%/h)"
        else:
            rul_line = f"RUL unavailable ({rul_reason}: no valid degradation trend)"
        expl = (
            [
                f"Diagnosis: {dx['label']}",
                *dx["evidence"],
                rul_line,
                f"Failure risk {s['risk']:.0%}",
                f"Cost-optimal repair window: within {opt_h}h (expected cost ${exp_cost:,}, {dt_avoided:.1f}h downtime avoided)"
                if (rul_p10 is not None and opt_h is not None and exp_cost is not None and dt_avoided is not None)
                else "Cost-optimal timing evaluated",
            ]
            if dx and s["status"] != "normal"
            else ["All signals track physics-informed RidgeCV baseline expectation."]
        )
        return {
            "action": action,
            "urgency": resolved["urgency"],
            "component": comp,
            "confidence": dx["confidence"] if dx else 0.92,
            "explanation": expl,
            "cost_if_ignored_usd": int(round(s["risk"] * self.costs["failure_usd"])) if resolved["urgency"] != "normal" else 0,
            "optimal_repair_at_h": opt_h if rul_p10 is not None else None,
            "act_by_hours": act_by_h,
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
        comp_group = _COMP_GROUPS.get(component)
        default_aiml = comp_group[0] if comp_group else "bearing"
        target_aiml = str((self.aiml.latest_diagnosis or {}).get("likely_source") or default_aiml)

        snap = self.aiml.state.snapshot()
        rate_per_h = 0.0
        try:
            if self._last_target_aiml == target_aiml and self._last_fc_aiml:
                rate_per_h = max(0.0, float(self._last_fc_aiml.get("rate_per_h") or 0.0))
            else:
                rate_per_h = max(0.0, float(self.aiml.forecast(target_aiml).get("rate_per_h") or 0.0))
        except Exception:
            rate_per_h = 0.0

        rul0_raw = s["rul_hours"].get("p50")
        rul_p10 = s["rul_hours"].get("p10")
        rul_p90 = s["rul_hours"].get("p90")
        display_comp = (s["diagnosis"] or {}).get("component") or component or "pump"

        sim = self._simulate_counterfactual(
            snapshot=snap,
            component=target_aiml,
            rate_per_h=rate_per_h,
            baseline=self.aiml.baseline,
            profile=self.profile,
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
            display_component=display_comp,
            hours=48,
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
            "optimizer_curve": sim.get("optimizer_curve"),
            "extrapolating": sim["extrapolating"],
            "assumptions": sim["assumptions"],
            "compute_ms": round((time.perf_counter() - t0) * 1000.0, 3),
        }

    def forecast(self, n: int = 120) -> dict[str, Any]:
        h = self.history(n)
        return {
            "rul_hours": self._current["rul_hours"],
            "rul_reason": self._current.get("rul_reason"),
            "prior_rul": self._current.get("prior_rul"),
            "risk": self._current["risk"],
            "series": [
                {
                    "tick": x["tick"],
                    "risk": x["risk"],
                    "rul_p50": x["rul_hours"]["p50"],
                    "rul_p10": x["rul_hours"]["p10"],
                    "rul_p90": x["rul_hours"]["p90"],
                    "rul_reason": x.get("rul_reason"),
                }
                for x in h
            ],
        }

    def rul_vs_truth(self, n: int = 300) -> dict[str, Any]:
        rows = list(self.truth.rows)[-n:]
        scored = [
            r for r in rows
            if r.get("has_rul", True) and r.get("p50") is not None and r.get("truth_rul") is not None
        ]
        view_rows = scored if scored else rows
        series = [
            {
                "tick": r["tick"],
                "scenario": r["scenario"],
                "truth_rul": round(r["truth_rul"], 1) if r["truth_rul"] is not None else None,
                "predicted_p50": r["p50"],
                "predicted_p10": r["p10"],
                "predicted_p90": r["p90"],
            }
            for r in view_rows
        ]
        if not scored:
            return {"series": series, "summary": {"mae_h": None, "coverage": None, "n": 0}, "note": NOTE_TRUTH}
        mae = sum(abs(r["p50"] - r["truth_rul"]) for r in scored) / len(scored)
        cov = sum(1 for r in scored if r["p10"] <= r["truth_rul"] <= r["p90"]) / len(scored)
        return {"series": series, "summary": {"mae_h": round(mae, 1), "coverage": round(cov, 3), "n": len(scored)}, "note": NOTE_TRUTH}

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
                if ep.get("first_detect_h") is not None and ep.get("start_h") is not None:
                    lat.append(max(0.0, (ep["first_detect_h"] - ep["start_h"]) * 3600.0))
                else:
                    lat.append(max(0.0, (ep["first_detect"] - ep["start"]) * self.samples_per_tick * SAMPLE_SECONDS))
            if ep["first_warn"] is not None and ep.get("first_warn_h") is not None:
                lead.append(max(0.0, self.episode_fail_h - ep["first_warn_h"]))
        if lat:
            out["detection_latency_s"] = round(sum(lat) / len(lat), 1)
        if lead:
            out["warning_lead_time_h"] = round(sum(lead) / len(lead), 1)
        return out
