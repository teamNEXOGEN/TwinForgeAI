"""Unified TwinForgeAI pipeline orchestrator for the centrifugal water pump digital twin."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from .anomaly import detector
from .anomaly.classifier import PumpFaultClassifier, trailing_z_std
from .anomaly.diagnose import diagnose_fault
from .decide.recommend import recommend
from .ingest.schema import strip_truth_columns
from .predict import trend
from .predict.forecaster import RULForecaster
from .preprocess.validate import validate
from .profile import load_profile
from .simulate.generator import generate, generate_pump
from .state.baseline import Baseline
from .storage.db import Store
from .twin.model import TwinState, update
from .twin.state_history import StateHistory
from .whatif import scenario

_DEFAULT_MODELS_DIR = Path(__file__).resolve().parents[2] / "models"


class Engine:
    """End-to-end causal pipeline: validate -> baseline -> anomaly -> predict -> twin -> decide/whatif."""

    def __init__(
        self,
        profile: Mapping[str, Any] | None = None,
        db: str = ":memory:",
        healthy: pd.DataFrame | None = None,
        models_dir: str | Path | None = None,
    ):
        self.profile: dict[str, Any] = dict(profile) if profile is not None else load_profile()
        self.models_dir: Path = Path(models_dir) if models_dir is not None else _DEFAULT_MODELS_DIR
        self.fault_classifier: PumpFaultClassifier | None = None
        self.rul_forecaster: RULForecaster | None = None

        is_pump = self.profile.get("asset_id") == "centrifugal_pump_01"
        loaded_baseline: Baseline | None = None
        if healthy is None and is_pump and (self.models_dir / "baseline_ridge.joblib").exists():
            try:
                loaded_baseline = Baseline.load(self.models_dir)
            except Exception:
                loaded_baseline = None

        if loaded_baseline is not None:
            self.baseline = loaded_baseline
        else:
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

        if is_pump:
            self.fault_classifier = PumpFaultClassifier.load(self.models_dir)
            self.rul_forecaster = RULForecaster.load(self.models_dir)

        self.store = Store(db)
        self.history: list[dict[str, Any]] = []
        self.state_history = StateHistory(max_len=500)
        self.reset()

    def adapt_to_asset(
        self,
        healthy: pd.DataFrame,
        validation_healthy: pd.DataFrame | None = None,
    ) -> None:
        """Re-calibrate the digital twin baseline to a physical pump's healthy telemetry."""
        clean_h, _ = validate(strip_truth_columns(healthy), self.profile)
        clean_v = (
            validate(strip_truth_columns(validation_healthy), self.profile)[0]
            if validation_healthy is not None
            else None
        )
        self.baseline = Baseline().fit(clean_h, self.profile, validation_healthy=clean_v)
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
        expected_df = self.baseline.expected(clean)
        measured_df = pd.DataFrame(
            {
                sig: pd.to_numeric(clean[sig], errors="coerce") if sig in clean.columns else float("nan")
                for sig in self.baseline.signals
            },
            index=clean.index,
        )
        resid = measured_df - expected_df

        smooth = max(1, int(self.profile["anomaly"].get("smooth", 15)))
        resid_tail = resid.iloc[-smooth:]
        signed_z_df = detector.signed_z_scores(
            resid_tail, self.baseline.sigma, smooth=smooth, profile=self.profile
        )
        scores = detector.score(resid, self.baseline.sigma, self.profile)
        alarm = detector.alerts(scores, self.profile)
        self.index = trend.degradation_index(resid, self.profile)

        self.latest_signed_z = {
            k: float(v) for k, v in signed_z_df.iloc[-1].to_dict().items()
        }
        self.latest_flags = {
            k: str(v) for k, v in flags.iloc[-1].to_dict().items()
        }

        spike_limits = {
            sig: 1.5 * float(spec["limit_delta"])
            for sig, spec in self.profile.get("signals", {}).items()
            if isinstance(spec, Mapping) and "limit_delta" in spec
        }
        spike_df = (
            detector.detect_spikes(clean[list(spike_limits)].iloc[-2:], spike_limits)
            if spike_limits
            else pd.DataFrame()
        )
        latest_spikes = (
            {k: bool(v) for k, v in spike_df.iloc[-1].to_dict().items()}
            if not spike_df.empty
            else {}
        )

        was = {c for c, s in self.state.components.items() if s.alert}
        update(
            self.state,
            clean.iloc[-1],
            flags.iloc[-1],
            expected_df.iloc[-1],
            scores.iloc[-1],
            alarm.iloc[-1],
            self.index.iloc[-1],
            self.profile,
        )

        snap = self.state.snapshot()
        active = [c for c, s in snap["components"].items() if s["alert"]]
        z_std = trailing_z_std(resid, self.baseline.sigma)
        self.latest_diagnosis = diagnose_fault(
            active_components=active,
            signed_z=self.latest_signed_z,
            profile=self.profile,
            quality_flags=self.latest_flags,
            spike_flags=latest_spikes,
            classifier=self.fault_classifier,
            z_std=z_std,
        )

        # Suppress false asset alarms when diagnosis isolates a pure single-sensor fault.
        if self.latest_diagnosis.get("status") == "sensor_fault":
            faulty_set = set(self.latest_diagnosis.get("faulty_sensors", []))
            for comp_name, comp_spec in self.profile["components"].items():
                comp_sigs = set(comp_spec.get("signals", []))
                if comp_sigs & faulty_set:
                    self.state.components[comp_name].alert = False
                    if comp_sigs <= faulty_set:
                        self.state.components[comp_name].data_quality = "unknown"
                    else:
                        self.state.components[comp_name].data_quality = "reduced"
            snap = self.state.snapshot()
            active = [c for c, s in snap["components"].items() if s["alert"]]

        self.store.save_state(snap)
        self.state_history.append(snap)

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
        return trend.forecast(
            self.index[component],
            self.profile,
            forecaster=self.rul_forecaster,
        )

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
