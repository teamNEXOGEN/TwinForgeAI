"""EngineService: the one object the API talks to. Wraps the engine, storage and the event log.

`EngineProtocol` is the contract an engine must satisfy. The built-in SimulatedEngine does;
the AiMl package (src/twinforge/engine.py) must provide an adapter with the same methods to
be selected with `engine: twinforge` in config/backend_settings.yaml.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from typing import Any, Optional, Protocol

from ..config import Settings
from ..core.errors import AppError, NotFoundError
from ..core.logging import get_logger
from ..core.middleware import LatencyTracker
from ..storage.repository import Repository
from .simulated_engine import SimulatedEngine
from .twinforge_adapter import TwinForgeAdapter

log = get_logger("engine")


class EngineProtocol(Protocol):
    episode: int

    def current(self) -> dict: ...
    def step(self) -> dict: ...
    def ingest(self, reading: dict) -> dict: ...
    def inject(self, name: str) -> dict: ...
    def reset(self) -> dict: ...
    def scenarios(self, include_extended: bool = False) -> list[str]: ...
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
    kwargs = dict(
        seed=settings.seed,
        history_size=settings.history_size,
        costs=settings.costs.model_dump(),
        thresholds=settings.thresholds.model_dump(),
    )
    if settings.engine == "simulated":
        return SimulatedEngine(**kwargs)
    return TwinForgeAdapter(**kwargs)


class EngineService:
    def __init__(self, settings: Settings, repo: Repository, latency: LatencyTracker, engine: Optional[EngineProtocol] = None):
        self.settings = settings
        self.repo = repo
        self.latency = latency
        self.engine = engine or build_engine(settings)
        self.playback = PlaybackState(playing=settings.autostart, speed=settings.default_speed)
        self._last_status = self.engine.current()["status"]
        self._flagged: set[str] = set()
        self._trip_logged = self.engine.current().get("pump_state") == "tripped"

    # ---- state -------------------------------------------------------------------
    def _decorate(self, state: dict) -> dict:
        rec = self.engine.recommendation()
        sig = f"{rec.get('action', '')}|{rec.get('urgency', '')}|{rec.get('component', '')}"
        rec_hash = hashlib.sha1(sig.encode("utf-8")).hexdigest()[:8]
        return {
            **state,
            "playing": self.playback.playing,
            "speed": self.playback.speed,
            "episode": self.engine.episode,
            "recommendation_hash": rec_hash,
            "event_count": self.repo.count_events(),
        }

    def current(self) -> dict:
        return self._decorate(self.engine.current())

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
    def scenarios(self, include_extended: bool = False) -> list[str]:
        return self.engine.scenarios(include_extended=include_extended)

    def inject(self, name: str) -> dict:
        try:
            state = self.engine.inject(name)
        except KeyError:
            raise AppError(f"unknown scenario '{name}'. Valid: {', '.join(self.engine.scenarios())}") from None
        self._flagged.clear()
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
        mode_label = "TwinForgeAI AI/ML engine" if self.settings.engine == "twinforge" else "Simulated engine"
        m["note"] = (f"{mode_label}; computed from {m['samples']} ticks of the current run. "
                     "Ground truth is used for evaluation only. RUL is least reliable in the first ~20 ticks of a fault, before a trend exists.")
        return m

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
