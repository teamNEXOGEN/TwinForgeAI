"""Unified TwinForgeAI pipeline orchestrator for the centrifugal water pump digital twin."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from .anomaly import detector
from .anomaly.classifier import PumpFaultClassifier, trailing_z_std
from .anomaly.diagnose import DiagnosisHysteresis, diagnose_fault
from .anomaly.sensor_fault import classify_sensor_vs_asset, detect_sensor_drift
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
from .utils.model_io import verify_or_recover_models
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
        on_manifest_mismatch: str | None = None,
    ):
        import os

        self.profile: dict[str, Any] = dict(profile) if profile is not None else load_profile()
        self.models_dir: Path = Path(models_dir) if models_dir is not None else _DEFAULT_MODELS_DIR
        self.fault_classifier: PumpFaultClassifier | None = None
        self.rul_forecaster: RULForecaster | None = None
        self.manifest_report: dict[str, Any] | None = None

        is_pump = self.profile.get("asset_id") == "centrifugal_pump_01"
        if healthy is None and is_pump:
            auto_retrain = os.environ.get("TWINFORGE_AUTO_RETRAIN", "").lower() in ("1", "true", "yes")
            mismatch_policy = on_manifest_mismatch or ("retrain" if auto_retrain else "warn")
            if (self.models_dir / "manifest.json").is_file() or mismatch_policy in ("error", "retrain"):
                self.manifest_report = verify_or_recover_models(self.models_dir, on_mismatch=mismatch_policy)
                if self.manifest_report.get("retrained"):
                    from .predict import clear_forecaster_cache

                    clear_forecaster_cache()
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
        self.diagnosis_hysteresis = DiagnosisHysteresis()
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
        self.latest_z_std: dict[str, float] = {}
        self.latest_drift_signals: list[str] = []
        self.latest_diagnosis: dict[str, Any] = {}
        self.state = TwinState(self.profile["asset_id"])
        self.state_history.clear()
        self.diagnosis_hysteresis.reset()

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
        signed_z_raw_df = detector.signed_z_scores(
            resid_tail, self.baseline.sigma, smooth=smooth, profile=self.profile
        )
        raw_signed_z = {
            k: float(v) for k, v in signed_z_raw_df.iloc[-1].to_dict().items()
        }
        raw_flags = {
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

        z_std_raw = trailing_z_std(resid, self.baseline.sigma)
        drift_window = max(120, 6 * smooth)
        drift_signals: list[str] = []
        for sig in self.baseline.signals:
            z_cur = raw_signed_z.get(sig)
            if (
                raw_flags.get(sig, "ok") == "ok"
                and z_cur is not None
                and not pd.isna(z_cur)
                and abs(float(z_cur)) >= 1.25
            ):
                s_blocks = (
                    resid[sig]
                    .iloc[-drift_window:]
                    .rolling(15, min_periods=5)
                    .mean()
                    .dropna()
                    .iloc[::5]
                )
                if len(s_blocks) >= 12 and detect_sensor_drift(
                    s_blocks, min_samples=12, slope_z_threshold=1.5
                )["drifting"]:
                    drift_signals.append(sig)

        prec_mat = getattr(self.baseline, "precision_matrix", None)
        cov_mat = getattr(self.baseline, "covariance_matrix", None)
        cov_sigs = getattr(self.baseline, "cov_signals", None)

        scores_raw = detector.score(
            resid,
            self.baseline.sigma,
            self.profile,
            precision_matrix=prec_mat,
            cov_signals=cov_sigs,
            covariance_matrix=cov_mat,
        )
        alarm_raw = detector.alerts(scores_raw, self.profile)
        pre_active = [c for c, v in alarm_raw.iloc[-1].items() if bool(v)]
        pre_sensor = classify_sensor_vs_asset(
            signed_z=raw_signed_z,
            quality_flags=raw_flags,
            spike_flags=latest_spikes,
            z_threshold=1.25 if pre_active else 3.0,
            z_std=z_std_raw,
            drift_signals=drift_signals,
        )
        masked_sensors = sorted(set(pre_sensor["faulty_sensors"]))

        resid_eff = detector.mask_residuals(resid, masked_sensors) if masked_sensors else resid
        scores = (
            detector.score(
                resid_eff,
                self.baseline.sigma,
                self.profile,
                precision_matrix=prec_mat,
                cov_signals=cov_sigs,
                covariance_matrix=cov_mat,
            )
            if masked_sensors
            else scores_raw
        )
        alarm = detector.alerts(scores, self.profile)
        self.index = trend.degradation_index(resid_eff, self.profile)

        self.latest_signed_z = raw_signed_z
        self.latest_flags = raw_flags
        self.latest_z_std = dict(z_std_raw)
        self.latest_drift_signals = list(drift_signals)
        effective_flags = dict(raw_flags)
        for s in masked_sensors:
            if effective_flags.get(s, "ok") == "ok":
                effective_flags[s] = "drift"

        was = {c for c, s in self.state.components.items() if s.alert}
        update(
            self.state,
            clean.iloc[-1],
            effective_flags,
            expected_df.iloc[-1],
            scores.iloc[-1],
            alarm.iloc[-1],
            self.index.iloc[-1],
            self.profile,
        )

        snap = self.state.snapshot()
        active = [c for c, s in snap["components"].items() if s["alert"]]
        self.latest_diagnosis = diagnose_fault(
            active_components=active,
            signed_z=raw_signed_z,
            profile=self.profile,
            quality_flags=raw_flags,
            spike_flags=latest_spikes,
            classifier=self.fault_classifier,
            z_std=z_std_raw,
            drift_signals=drift_signals,
            hysteresis=self.diagnosis_hysteresis,
        )

        # Suppress false asset alerts and hold health when diagnosis isolates a pure sensor fault.
        if self.latest_diagnosis.get("status") == "sensor_fault":
            faulty_set = set(self.latest_diagnosis.get("faulty_sensors", []))
            for comp_name, comp_spec in self.profile["components"].items():
                comp_sigs = set(comp_spec.get("signals", []))
                if comp_sigs & faulty_set:
                    self.state.components[comp_name].alert = False
                    if comp_sigs <= faulty_set:
                        all_raw_dead = all(
                            raw_flags.get(s, "missing") in ("missing", "stuck", "out_of_range")
                            for s in comp_sigs
                        )
                        self.state.components[comp_name].data_quality = (
                            "unknown" if all_raw_dead else "reduced"
                        )
                    else:
                        self.state.components[comp_name].data_quality = "reduced"
            snap = self.state.snapshot()
            active = [c for c, s in snap["components"].items() if s["alert"]]

        if active:
            crit = any(self.state.components[c].index >= 1.0 for c in active)
            self.state.status = "critical" if crit else "warning"
            self.state.status_reason = str(
                self.latest_diagnosis.get("likely_failure_mode") or "asset_degradation"
            )
        elif self.latest_diagnosis.get("status") == "sensor_fault" or masked_sensors:
            self.state.status = "warning"
            self.state.status_reason = "sensor fault"
        else:
            self.state.status = "normal"
            self.state.status_reason = "normal"
        snap = self.state.snapshot()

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
        comp_sigs = set(self.profile.get("components", {}).get(component, {}).get("signals", []))
        faulty_set = set((self.latest_diagnosis or {}).get("faulty_sensors", []))
        if comp_sigs and comp_sigs <= faulty_set:
            return {
                "status": "no_trend",
                "reason": "no_trend",
                "rul_h": None,
                "rul_p20_h": None,
                "rul_p25_h": None,
                "rul_low_h": None,
                "rul_high_h": None,
                "risk_in_horizon": None,
                "rate_per_h": 0.0,
            }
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
        """Run baseline, modified, and sensitivity what-if simulations on a copy of the current snapshot."""
        snap = self.state.snapshot()
        fc = self.forecast(component)
        rate = fc["rate_per_h"]
        base_out = scenario.run(
            snap,
            component,
            rate,
            self.baseline,
            self.profile,
            rul_h=fc.get("rul_h"),
            rul_low_h=fc.get("rul_low_h"),
            rul_high_h=fc.get("rul_high_h"),
        )
        mod_out = scenario.run(
            snap,
            component,
            rate,
            self.baseline,
            self.profile,
            rul_h=fc.get("rul_h"),
            rul_low_h=fc.get("rul_low_h"),
            rul_high_h=fc.get("rul_high_h"),
            **changes,
        )
        sens_out = scenario.run_sensitivity(
            snap,
            component=component,
            rate_per_h=rate,
            baseline=self.baseline,
            profile=self.profile,
            load_factor=float(changes.get("load_factor", 1.0)),
            ambient_delta=float(changes.get("ambient_delta", 0.0)),
            extra_damage=float(changes.get("extra_damage", 0.0)),
            repair_at_h=changes.get("repair_at_h"),
            hours=int(changes.get("hours", 48)),
            rul_h=fc.get("rul_h"),
            rul_low_h=fc.get("rul_low_h"),
            rul_high_h=fc.get("rul_high_h"),
            risk0=fc.get("risk_in_horizon"),
        )
        result = {
            "baseline": base_out,
            "modified": mod_out,
            "sensitivity_band": sens_out,
            "assumptions": list(mod_out.get("assumptions", [])),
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
