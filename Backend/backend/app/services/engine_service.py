"""EngineService: the one object the API talks to. Wraps the engine, storage and the event log.

`EngineProtocol` is the contract an engine must satisfy. The built-in SimulatedEngine does;
the AiMl package (src/twinforge/engine.py) must provide an adapter with the same methods to
be selected with `engine: twinforge` in config/backend_settings.yaml.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Any, Optional, Protocol

import numpy as np
import sklearn

from ..config import Settings
from ..core.errors import AppError, NotFoundError, ValidationFailure
from ..core.logging import get_logger
from ..core.middleware import LatencyTracker
from ..storage.repository import Repository
from .scenario_catalog import list_scenario_metadata, scenario_public_metadata
from .simulated_engine import SimulatedEngine
from .twinforge_adapter import TwinForgeAdapter, inspect_model_artifacts

log = get_logger("engine")


class EngineProtocol(Protocol):
    episode: int

    def current(self) -> dict: ...
    def current_v2(self) -> dict: ...
    def step(self) -> dict: ...
    def ingest(self, reading: dict) -> dict: ...
    def inject(
        self,
        name: str,
        *,
        severity: float = 1.0,
        onset_offset_h: float = 0.0,
        seed: Optional[int] = None,
    ) -> dict: ...
    def reset(self) -> dict: ...
    def scenarios(self, include_extended: bool = True) -> list[str]: ...
    def engine_info(self) -> dict[str, Any]: ...
    def history(self, n: int = 120) -> list[dict]: ...
    def whatif(
        self,
        load_delta_pct: float = 0,
        ambient_delta_c: float = 0,
        delay_maintenance_days: float = 0,
        component: str = "bearings",
        extra_damage_pct: float = 0,
        sensor_fault: str = "none",
        repair_at_h: Optional[float] = None,
    ) -> dict: ...
    def recommendation(self) -> dict: ...
    def forecast(self, n: int = 120) -> dict: ...
    def graph(self) -> dict: ...
    def failure_modes(self, include_extended: bool = False) -> dict: ...
    def rul_vs_truth(self, n: int = 300) -> dict: ...
    def metrics(self) -> dict: ...


@dataclass
class PlaybackState:
    playing: bool = True
    speed: float = 1.0


APPROVAL_TEXT = {"approve": "Engineer approved the recommendation", "reject": "Engineer rejected the recommendation", "modify": "Engineer modified the recommendation"}
LEVEL = {"normal": "info", "warning": "warning", "critical": "critical"}


def build_engine(settings: Settings) -> EngineProtocol:
    kwargs: dict[str, Any] = dict(
        seed=settings.seed,
        history_size=settings.history_size,
        costs=settings.costs.model_dump(),
        thresholds=settings.thresholds.model_dump(),
    )
    if settings.engine == "fallback":
        return SimulatedEngine(**kwargs)
    return TwinForgeAdapter(**kwargs, models_dir=settings.models_dir, samples_per_tick=settings.samples_per_tick)


class EngineService:
    def __init__(self, settings: Settings, repo: Repository, latency: LatencyTracker, engine: Optional[EngineProtocol] = None):
        self.settings = settings
        self.repo = repo
        self.latency = latency
        self.ws_latency = LatencyTracker(size=2000)
        self.engine = engine or build_engine(settings)
        self._saved_forecaster: Any = None
        self.startup_degraded: bool = False
        self.startup_errors: list[str] = []
        self.playback = PlaybackState(playing=settings.autostart, speed=settings.default_speed)
        self._last_status = self.engine.current()["status"]
        self._flagged: set[str] = set()
        self._trip_logged = self.engine.current().get("pump_state") == "tripped"

    def run_startup_self_test(self) -> dict[str, Any]:
        """Validate AI/ML models and prediction ranges when using twinforge engine."""
        if isinstance(self.engine, TwinForgeAdapter):
            report = self.engine.verify_models_and_selftest()
            self.startup_degraded = not report["ok"]
            self.startup_errors = list(report["errors"])
            return report
        models_dir = Path(self.settings.models_dir) if self.settings.models_dir else (Path(__file__).resolve().parents[4] / "models")
        return {
            "ok": True,
            "errors": [],
            "models": inspect_model_artifacts(models_dir),
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
        }

    def health_report(self) -> dict[str, Any]:
        """Return live engine mode, per-model loaded/version/sha256, and runtime versions."""
        info = self._engine_meta()
        if isinstance(self.engine, TwinForgeAdapter):
            rep = self.engine.verify_models_and_selftest()
            degraded = self.startup_degraded or (not rep["ok"])
            errors = list(dict.fromkeys([*self.startup_errors, *rep["errors"]]))
            return {
                "engine": "twinforge",
                "degraded": degraded,
                "errors": errors,
                "models": rep["models"],
                "scikit_learn": rep["scikit_learn"],
                "numpy": rep["numpy"],
            }
        models_dir = Path(self.settings.models_dir) if self.settings.models_dir else (Path(__file__).resolve().parents[4] / "models")
        return {
            "engine": info.get("engine_mode", "fallback"),
            "degraded": self.startup_degraded,
            "errors": list(self.startup_errors),
            "models": inspect_model_artifacts(models_dir),
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
        }

    def switch_engine(self, mode: str) -> dict[str, Any]:
        """Switch live backend engine mode ('twinforge' or 'fallback') immediately."""
        if mode not in ("twinforge", "fallback"):
            raise AppError(f"unknown engine mode '{mode}'. Valid: twinforge, fallback")
        kwargs = dict(
            seed=self.settings.seed,
            history_size=self.settings.history_size,
            costs=self.settings.costs.model_dump(),
            thresholds=self.settings.thresholds.model_dump(),
        )
        if mode == "fallback":
            self.engine = SimulatedEngine(**kwargs)
            self._saved_forecaster = None
        else:
            if not isinstance(self.engine, TwinForgeAdapter):
                self.engine = TwinForgeAdapter(**kwargs, models_dir=self.settings.models_dir, samples_per_tick=self.settings.samples_per_tick)
                self._saved_forecaster = None
            elif getattr(self.engine.aiml, "rul_forecaster", None) is None and self._saved_forecaster is not None:
                self.engine.aiml.rul_forecaster = self._saved_forecaster
                self._saved_forecaster = None
        self._flagged.clear()
        self._last_status = self.engine.current()["status"]
        self._trip_logged = self.engine.current().get("pump_state") == "tripped"
        info = self._engine_meta()
        lvl = "warning" if info.get("is_fallback") else "info"
        self.repo.add_event(lvl, f"Engine mode switched to {info.get('engine_mode', mode)}")
        return self.current()

    # ---- state -------------------------------------------------------------------
    def _engine_meta(self) -> dict[str, Any]:
        if hasattr(self.engine, "engine_info"):
            return dict(self.engine.engine_info())
        mode = "simulated" if isinstance(self.engine, SimulatedEngine) else self.settings.engine
        return {
            "engine_mode": mode,
            "is_fallback": mode != "twinforge",
            "forecaster_loaded": mode == "twinforge",
            "model_versions": {},
            "twin_clock": "",
        }

    def _decorate(self, state: dict) -> dict:
        rec = self.engine.recommendation()
        sig = f"{rec.get('action', '')}|{rec.get('urgency', '')}|{rec.get('component', '')}"
        rec_hash = hashlib.sha1(sig.encode("utf-8")).hexdigest()[:8]
        info = self._engine_meta()
        return {
            **state,
            "playing": self.playback.playing,
            "speed": self.playback.speed,
            "episode": self.engine.episode,
            "recommendation_hash": rec_hash,
            "event_count": self.repo.count_events(),
            "engine_mode": info.get("engine_mode", self.settings.engine),
            "is_fallback": bool(info.get("is_fallback", False)),
            "forecaster_loaded": bool(info.get("forecaster_loaded", False)),
            "model_versions": dict(info.get("model_versions", {})),
            "twin_clock": state.get("twin_clock") or info.get("twin_clock", ""),
            "twin_time": state.get("twin_time") or info.get("twin_time") or {
                "iso": state.get("twin_clock") or info.get("twin_clock", ""),
                "hours": 0.0,
            },
        }

    def current(self) -> dict:
        return self._decorate(self.engine.current())

    def current_v2(self) -> dict:
        v2 = dict(self.engine.current_v2())
        v2["playing"] = self.playback.playing
        v2["speed"] = self.playback.speed
        return v2

    def _publish(self, state: dict) -> dict:
        """Persist, log notable transitions, return the decorated state."""
        state = self._decorate(state)
        if self.settings.persist_every_tick:
            self.repo.add_state(state)
        if state["status"] != self._last_status:
            dx = state["diagnosis"]["label"] if state["diagnosis"] else "no diagnosis"
            self.repo.add_event(LEVEL[state["status"]], f"Status changed: {self._last_status} -> {state['status']} ({dx})")
            self._last_status = state["status"]
        tripped = state.get("pump_state") == "tripped"
        if tripped and not self._trip_logged:
            if state["trip"].get("kind") == "shutdown":
                self.repo.add_event("critical", f"{state['trip']['reason']}. Pump stopped.")
            else:
                self.repo.add_event("critical", f"Protection trip: {state['trip']['reason']}. Pump stopped.")
        self._trip_logged = tripped
        for k, q in state["quality"].items():
            key = f"{k}:{q}"
            if q != "ok" and key not in self._flagged:
                self._flagged.add(key)
                self.repo.add_event("warning", f"Sensor fault detected: {k} is {q}")
        return state

    def step(self) -> dict:
        return self._publish(self.engine.step())

    def ingest(self, reading: dict) -> dict:
        return self._publish(self.engine.ingest(reading))

    def history(self, n: int) -> list[dict]:
        return [self._decorate(s) for s in self.engine.history(n)]

    # ---- control -----------------------------------------------------------------
    def scenarios(self, include_extended: bool = True) -> list[str]:
        return self.engine.scenarios(include_extended=include_extended)

    def scenario_metadata(self, include_extended: bool = True) -> list[dict[str, Any]]:
        fn = getattr(self.engine, "scenario_metadata", None)
        if callable(fn):
            return fn(include_extended=include_extended)
        return list_scenario_metadata(include_extended=include_extended)

    def get_scenario_metadata(self, name: str) -> dict[str, Any]:
        return scenario_public_metadata(name)

    def inject(
        self,
        name: str,
        *,
        severity: float = 1.0,
        onset_offset_h: float = 0.0,
        seed: Optional[int] = None,
    ) -> dict:
        try:
            state = self.engine.inject(
                name,
                severity=severity,
                onset_offset_h=onset_offset_h,
                seed=seed,
            )
        except KeyError:
            valid = self.engine.scenarios(include_extended=True)
            raise ValidationFailure(
                f"unknown scenario '{name}'. Valid scenarios: {', '.join(valid)}",
                detail={"valid_scenarios": valid},
            ) from None
        except ValueError as exc:
            raise ValidationFailure(str(exc)) from None
        self._flagged.clear()
        if severity != 1.0 or onset_offset_h != 0.0 or seed is not None:
            self.repo.add_event(
                "info",
                f"Scenario injected: {name} (severity={severity:.2f}, onset_offset_h={onset_offset_h:+.1f}h, seed={seed})",
            )
        else:
            self.repo.add_event("info", f"Scenario injected: {name}")
        self._last_status = state["status"]
        return self._publish(state)

    def reset(self) -> dict:
        state = self.engine.reset()
        self._flagged.clear()
        self.repo.clear_states()
        self.repo.add_event("info", "Twin reset to normal operation")
        self._last_status = state["status"]
        return self._publish(state)

    # ---- analysis ----------------------------------------------------------------
    def recommendation(self) -> dict:
        rec = self.engine.recommendation()
        a = self.repo.latest_approval(self.engine.episode)
        rec["approval"] = {"decision": a.decision, "ts": a.ts, "note": a.note, "episode": a.episode} if a else None
        return rec

    def whatif(self, params: dict) -> dict:
        res = self.engine.whatif(**params)
        self.repo.add_whatif_run(res["inputs"], res["result"])
        return res

    def forecast(self, n: int = 120) -> dict:
        return self.engine.forecast(n)

    def components(self) -> list[dict]:
        return self.current()["components"]

    def graph(self) -> dict:
        return self.engine.graph()

    def failure_modes(self, include_extended: bool = False) -> dict:
        return self.engine.failure_modes(include_extended=include_extended)

    def rul_vs_truth(self, n: int = 300) -> dict:
        return self.engine.rul_vs_truth(n)

    def metrics(self) -> dict:
        m = self.engine.metrics()
        lat = self.latency.summary()
        cyc = sorted(s["cycle_ms"] for s in self.engine.history(self.settings.history_size))
        m["api_p95_ms"] = lat["p95_ms"]
        m["cycle_p95_ms"] = round(cyc[int(0.95 * (len(cyc) - 1))], 3) if cyc else None
        info = self._engine_meta()
        mode = info.get("engine_mode", self.settings.engine)
        mode_label = (
            "TwinForgeAI AI/ML engine"
            if mode == "twinforge"
            else ("TwinForgeAI fallback engine" if mode == "fallback" else "Simulated engine")
        )
        m["note"] = (f"{mode_label}; computed from {m['samples']} ticks of the current run. "
                     "Ground truth is used for evaluation only. RUL is least reliable in the first ~20 ticks of a fault, before a trend exists.")
        return m

    def record_ws_latency(self, ms: float) -> None:
        self.ws_latency.add(ms)

    def live_evaluation(self) -> dict[str, Any]:
        """Compute live per-episode evaluation, reliability curve, confusion matrix, and ingest->WS latency."""
        truth_obj = getattr(self.engine, "truth", None)
        rows = list(getattr(truth_obj, "rows", []))
        episodes_meta = dict(getattr(truth_obj, "episodes", {}))

        samples_per_tick = int(getattr(self.engine, "samples_per_tick", 1))
        episode_fail_h = float(getattr(self.engine, "episode_fail_h", 720.0))

        def _summarize_rows(subset: list[dict[str, Any]], ep_id: Optional[int] = None) -> dict[str, Any]:
            tp = sum(1 for r in subset if r.get("fault_active") and r.get("detected"))
            fp = sum(1 for r in subset if not r.get("fault_active") and r.get("detected"))
            fn = sum(1 for r in subset if r.get("fault_active") and not r.get("detected"))
            tn = sum(1 for r in subset if not r.get("fault_active") and not r.get("detected"))
            prec = round(tp / (tp + fp), 4) if (tp + fp) else None
            rec = round(tp / (tp + fn), 4) if (tp + fn) else None
            f1 = round(2 * prec * rec / (prec + rec), 4) if (prec is not None and rec is not None and (prec + rec)) else None
            far = round(fp / (fp + tn), 4) if (fp + tn) else None

            scored = [
                r for r in subset
                if r.get("has_rul", True) and r.get("p50") is not None and r.get("truth_rul") is not None
            ]
            mae_h = round(sum(abs(r["p50"] - r["truth_rul"]) for r in scored) / len(scored), 2) if scored else None
            cov = (
                round(sum(1 for r in scored if r["p10"] <= r["truth_rul"] <= r["p90"]) / len(scored), 4)
                if scored
                else None
            )

            risk_rows = [r for r in subset if r.get("risk") is not None]
            brier = (
                round(
                    sum((float(r["risk"]) - (1.0 if r.get("fault_active") else 0.0)) ** 2 for r in risk_rows)
                    / len(risk_rows),
                    4,
                )
                if risk_rows
                else None
            )

            lat_vals, lead_vals = [], []
            ep_items = [(ep_id, episodes_meta[ep_id])] if (ep_id is not None and ep_id in episodes_meta) else list(episodes_meta.items())
            for _, ep in ep_items:
                if ep.get("first_detect") is not None:
                    if ep.get("first_detect_h") is not None and ep.get("start_h") is not None:
                        lat_vals.append(max(0.0, (ep["first_detect_h"] - ep["start_h"]) * 3600.0))
                    else:
                        lat_vals.append(max(0.0, (ep["first_detect"] - ep["start"]) * samples_per_tick * 60.0))
                if ep.get("first_warn") is not None and ep.get("first_warn_h") is not None:
                    lead_vals.append(max(0.0, episode_fail_h - ep["first_warn_h"]))

            det_lat_s = round(sum(lat_vals) / len(lat_vals), 1) if lat_vals else None
            lead_h = round(sum(lead_vals) / len(lead_vals), 1) if lead_vals else None
            return {
                "samples": len(subset),
                "scored_rul_samples": len(scored),
                "tp": tp,
                "fp": fp,
                "fn": fn,
                "tn": tn,
                "precision": prec,
                "recall": rec,
                "f1": f1,
                "false_alarm_rate": far,
                "detection_latency_s": det_lat_s,
                "rul_mae_h": mae_h,
                "rul_coverage": cov,
                "warning_lead_time_h": lead_h,
                "brier_score": brier,
            }

        overall = _summarize_rows(rows)

        # Group by episode
        by_ep: dict[int, list[dict[str, Any]]] = {}
        for r in rows:
            by_ep.setdefault(int(r.get("episode", 0)), []).append(r)

        per_episode = []
        for ep_id in sorted(by_ep.keys()):
            ep_rows = by_ep[ep_id]
            ep_sum = _summarize_rows(ep_rows, ep_id=ep_id)
            per_episode.append({
                "episode": ep_id,
                "scenario": str(ep_rows[-1].get("scenario") or "unknown"),
                **ep_sum,
            })

        # Reliability calibration bins (5 equal bins on [0, 1])
        edges = [(0.0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.0)]
        reliability_bins = []
        for lo, hi in edges:
            in_bin = [
                r for r in rows
                if r.get("risk") is not None
                and ((lo <= float(r["risk"]) < hi) if hi < 1.0 else (lo <= float(r["risk"]) <= 1.0))
            ]
            if in_bin:
                mp = round(sum(float(r["risk"]) for r in in_bin) / len(in_bin), 4)
                of = round(sum(1.0 if r.get("fault_active") else 0.0 for r in in_bin) / len(in_bin), 4)
                gap = round(abs(mp - of), 4)
            else:
                mp = of = gap = None
            reliability_bins.append({
                "bin_lower": lo,
                "bin_upper": hi,
                "count": len(in_bin),
                "mean_predicted_prob": mp,
                "observed_frequency": of,
                "abs_gap": gap,
            })

        # Binary detection confusion matrix (Normal vs Fault)
        tp, fp, fn, tn = overall["tp"], overall["fp"], overall["fn"], overall["tn"]
        total_cm = tp + fp + fn + tn
        cm_acc = round((tp + tn) / total_cm, 4) if total_cm > 0 else None
        confusion_matrix = {
            "labels": ["Healthy", "Fault"],
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "total": total_cm,
            "accuracy": cm_acc,
            "matrix": [[tn, fp], [fn, tp]],
        }

        # Latency percentiles + histograms (Ingest -> WebSocket push, API, Engine cycle)
        cyc_tracker = LatencyTracker(size=self.settings.history_size)
        for s in self.engine.history(self.settings.history_size):
            if s.get("cycle_ms") is not None:
                cyc_tracker.add(float(s["cycle_ms"]))

        info = self._engine_meta()
        return {
            "engine_mode": info.get("engine_mode", self.settings.engine),
            "overall": overall,
            "per_episode": per_episode,
            "confusion_matrix": confusion_matrix,
            "reliability_bins": reliability_bins,
            "latency": {
                "ingest_to_ws_ms": self.ws_latency.detailed_summary(),
                "api_ms": self.latency.detailed_summary(),
                "cycle_ms": cyc_tracker.detailed_summary(),
            },
            "ground_truth_label": "GROUND TRUTH (Evaluation Only — never fed into twin pipeline)",
        }

    def events(self, limit: int = 100) -> list[dict]:
        return [{"ts": e.ts, "level": e.level, "message": e.message} for e in self.repo.list_events(limit)]

    def approve(self, decision: str, note: str) -> dict:
        a = self.repo.add_approval(decision, note, self.engine.episode)
        self.repo.add_event("info", APPROVAL_TEXT[decision])
        return {"decision": a.decision, "ts": a.ts, "note": a.note, "episode": a.episode}

    def maintenance_from_recommendation(self) -> Any:
        rec = self.engine.recommendation()
        if rec["urgency"] == "normal":
            raise NotFoundError("No maintenance is recommended right now")
        due = 0.0 if rec["urgency"] == "critical" else 72.0
        wo = self.repo.add_work_order(rec["component"], rec["action"], "urgent" if rec["urgency"] == "critical" else "high", due, "Created from the twin's recommendation")
        self.repo.add_event("info", f"Work order #{wo.id} created: {wo.action}")
        return wo
