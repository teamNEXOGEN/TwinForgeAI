"""Unified TwinForgeAI pipeline orchestrator used by API, tests, and evaluation."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import pandas as pd

from .anomaly import detector
from .decide.recommend import recommend
from .ingest.schema import strip_truth_columns
from .predict import trend
from .preprocess.validate import validate
from .profile import load_profile
from .simulate.generator import generate, generate_pump
from .state.baseline import Baseline
from .storage.db import Store
from .twin.model import TwinState, update
from .twin.state_history import StateHistory
from .whatif import scenario


class Engine:
    """End-to-end causal pipeline: validate -> baseline -> anomaly -> predict -> twin -> decide/whatif."""

    def __init__(
        self,
        profile: Mapping[str, Any] | None = None,
        db: str = ":memory:",
        healthy: pd.DataFrame | None = None,
    ):
        self.profile: dict[str, Any] = dict(profile) if profile is not None else load_profile()
        if healthy is None:
            if "vibration" in self.profile.get("signals", {}):
                healthy, _ = generate_pump(hours=96, seed=100)
            else:
                healthy, _ = generate(hours=96, seed=100)

        healthy_clean, _ = validate(strip_truth_columns(healthy), self.profile)
        self.baseline = Baseline().fit(healthy_clean, self.profile)
        self.store = Store(db)
        self.history: list[dict[str, Any]] = []
        self.state_history = StateHistory(max_len=500)
        self.reset()

    def reset(self) -> None:
        """Clear live rolling buffer and reset twin state."""
        self.buffer = pd.DataFrame()
        self.index = pd.DataFrame()
        self.state = TwinState(self.profile["asset_id"])
        self.state_history.clear()

    def ingest(self, rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        """Ingest chronologically newer telemetry rows and update twin state."""
        if not rows:
            raise ValueError("at least one telemetry row is required")

        new = strip_truth_columns(pd.DataFrame(rows))
        new["timestamp"] = pd.to_datetime(new["timestamp"])
        if len(self.buffer) and new["timestamp"].min() <= self.buffer["timestamp"].iloc[-1]:
            raise ValueError("timestamps must be newer than data already received")

        self.buffer = (
            pd.concat([self.buffer, new.sort_values("timestamp")], ignore_index=True)
            .tail(1500)
            .reset_index(drop=True)
        )

        clean, flags = validate(self.buffer, self.profile)
        resid = self.baseline.residuals(clean)
        scores = detector.score(resid, self.baseline.sigma, self.profile)
        alarm = detector.alerts(scores, self.profile)
        self.index = trend.degradation_index(resid, self.profile)

        was = {c for c, s in self.state.components.items() if s.alert}
        update(
            self.state,
            clean.iloc[-1],
            flags.iloc[-1],
            self.baseline.expected(clean.tail(1)).iloc[0],
            scores.iloc[-1],
            alarm.iloc[-1],
            self.index.iloc[-1],
            self.profile,
        )

        snap = self.state.snapshot()
        self.store.save_state(snap)
        self.state_history.append(snap)

        active = [c for c, s in snap["components"].items() if s["alert"]]
        for comp in set(active) - was:
            self.store.log(
                snap["timestamp"],
                "alert",
                {"component": comp, "likely_source": detector.diagnose(active, self.profile)},
            )

        return snap

    def forecast(self, component: str) -> dict[str, Any]:
        """Compute RUL range and horizon risk for `component` from past residuals only."""
        if component not in self.index.columns:
            raise KeyError(f"Unknown component or no telemetry received for '{component}'")
        return trend.forecast(self.index[component], self.profile)

    def advise(self, component: str, failure_mode: str | None = None) -> dict[str, Any]:
        """Generate an explainable maintenance recommendation for `component`."""
        return recommend(
            component,
            self.state.snapshot(),
            self.forecast(component),
            self.profile,
            self.history,
            failure_mode=failure_mode,
        )

    def what_if(self, component: str, **changes: Any) -> dict[str, Any]:
        """Run baseline and modified what-if simulations on a copy of the current snapshot."""
        snap = self.state.snapshot()
        rate = self.forecast(component)["rate_per_h"]
        result = {
            "baseline": scenario.run(snap, component, rate, self.baseline, self.profile),
            "modified": scenario.run(snap, component, rate, self.baseline, self.profile, **changes),
        }
        self.store.log(
            snap["timestamp"],
            "scenario",
            {
                "component": component,
                "changes": changes,
                "hours_to_limit": result["modified"]["hours_to_limit"],
            },
        )
        return result
