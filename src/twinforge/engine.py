"""Unified TwinForgeAI pipeline orchestrator for the centrifugal water pump digital twin."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import pandas as pd

from .anomaly import detector
from .anomaly.diagnose import diagnose_fault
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
                # Cover full load and ambient operating envelope during healthy training.
                healthy, _ = generate_pump(
                    hours=96,
                    seed=100,
                    load_mean=0.80,
                    load_amp=0.45,
                    ambient_mean=28.0,
                    ambient_amp=12.0,
                )
            else:
                healthy, _ = generate(hours=96, seed=100, asset="demo")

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
        self.latest_signed_z: dict[str, float] = {}
        self.latest_flags: dict[str, str] = {}
        self.latest_diagnosis: dict[str, Any] = {}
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
        smooth = int(self.profile["anomaly"].get("smooth", 15))
        signed_z_df = detector.signed_z_scores(resid, self.baseline.sigma, smooth=smooth)
        scores = detector.score(resid, self.baseline.sigma, self.profile)
        alarm = detector.alerts(scores, self.profile)
        self.index = trend.degradation_index(resid, self.profile)

        self.latest_signed_z = {
            k: float(v) for k, v in signed_z_df.iloc[-1].to_dict().items()
        }
        self.latest_flags = {
            k: str(v) for k, v in flags.iloc[-1].to_dict().items()
        }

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
        self.latest_diagnosis = diagnose_fault(
            active_components=active,
            signed_z=self.latest_signed_z,
            profile=self.profile,
            quality_flags=self.latest_flags,
        )

        for comp in set(active) - was:
            self.store.log(
                snap["timestamp"],
                "alert",
                {
                    "component": comp,
                    "likely_source": detector.diagnose(active, self.profile, signed_z=self.latest_signed_z),
                    "likely_failure_mode": self.latest_diagnosis.get("likely_failure_mode"),
                },
            )

        return snap

    def diagnose(self) -> dict[str, Any]:
        """Return latest fault diagnosis combining causal graph, failure modes, and sensor checks."""
        return dict(self.latest_diagnosis)

    def forecast(self, component: str) -> dict[str, Any]:
        """Compute RUL range and horizon risk for `component` from past residuals only."""
        if component not in self.index.columns:
            raise KeyError(f"Unknown component or no telemetry received for '{component}'")
        return trend.forecast(self.index[component], self.profile)

    def advise(self, component: str, failure_mode: str | None = None) -> dict[str, Any]:
        """Generate an explainable maintenance recommendation for `component`."""
        mode = failure_mode
        if mode is None and self.latest_diagnosis:
            if self.latest_diagnosis.get("status") == "sensor_fault":
                mode = "sensor_fault"
            elif self.latest_diagnosis.get("likely_source") == component:
                mode = self.latest_diagnosis.get("likely_failure_mode")

        return recommend(
            component,
            self.state.snapshot(),
            self.forecast(component),
            self.profile,
            self.history,
            failure_mode=mode,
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
