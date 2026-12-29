"""Tests for sensor-fault vs. asset-fault separation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tests.conftest import make_engine
from twinforge.anomaly import alerts, classify_sensor_vs_asset, detect_sensor_drift, score
from twinforge.predict import degradation_index
from twinforge.simulate.faults import apply_pump_fault_effects, degradation_curve
from twinforge.simulate.pump_model import simulate_healthy_pump_signals


class TestSensorFault(unittest.TestCase):
    def test_isolated_bias_or_bad_flag_is_sensor_fault(self) -> None:
        flagged = classify_sensor_vs_asset(
            {"vibration": 0.2, "bearing_temp": 6.0},
            quality_flags={"vibration": "ok", "bearing_temp": "missing"},
        )
        self.assertTrue(flagged["is_sensor_fault"])

        isolated = classify_sensor_vs_asset(
            {"vibration": 0.1, "bearing_temp": 5.5},
            quality_flags={"vibration": "ok", "bearing_temp": "ok"},
        )
        self.assertEqual(isolated["classification"], "sensor_fault")

    def test_coupled_deviation_is_asset_fault(self) -> None:
        coupled = classify_sensor_vs_asset(
            {"vibration": 4.8, "bearing_temp": 4.2},
            quality_flags={"vibration": "ok", "bearing_temp": "ok"},
        )
        self.assertEqual(coupled["classification"], "asset_fault")

    def test_detect_sensor_drift(self) -> None:
        res = detect_sensor_drift(np.linspace(0.0, 5.0, 40))
        self.assertTrue(res["drifting"])

    def _run_sensor_scenario(self, kind: str, ticks: int = 130, samples_per_tick: int = 30):
        eng = make_engine()
        rng = np.random.default_rng(42)
        ts0 = datetime(2027, 1, 1, tzinfo=timezone.utc)
        total = ticks * samples_per_tick
        t_h = np.arange(1, total + 1, dtype=float) / 60.0
        load = np.clip(0.75 + 0.30 * np.sin(2.0 * np.pi * t_h / 24.0) + rng.normal(0.0, 0.03, total), 0.2, 1.45)
        amb = 28.0 + 8.0 * np.sin(2.0 * np.pi * (t_h - 3.0) / 24.0) + rng.normal(0.0, 0.3, total)
        sigs = simulate_healthy_pump_signals(load, amb, rng)
        if kind == "drift":
            sigs["bearing_temp"] = sigs["bearing_temp"] + 0.4 * t_h
        elif kind == "stuck":
            sigs["vibration"][:] = float(sigs["vibration"][0])
        elif kind == "dropout":
            sigs["bearing_temp"][:] = np.nan
        elif kind == "single_channel_drift":
            sigs["seal_leakage"] = sigs["seal_leakage"] + 0.25 * t_h

        snaps = []
        for tick in range(ticks):
            rows = []
            for i in range(tick * samples_per_tick, (tick + 1) * samples_per_tick):
                row = {
                    "timestamp": (ts0 + timedelta(seconds=60 * (i + 1))).isoformat(),
                    "load": float(load[i]),
                    "ambient_temp": float(amb[i]),
                }
                for k, arr in sigs.items():
                    v = float(arr[i])
                    row[k] = None if np.isnan(v) else v
                rows.append(row)
            snaps.append(eng.ingest(rows))
        return eng, snaps

    def test_sensor_drift_never_critical_and_health_drop_under_5pct_over_130_ticks(self) -> None:
        eng, snaps = self._run_sensor_scenario("drift", ticks=130)
        initial_min = min(c["health"] for c in snaps[0]["components"].values())
        min_health = min(c["health"] for s in snaps for c in s["components"].values())
        self.assertLess(initial_min - min_health, 5.0)
        self.assertTrue(all(s["status"] != "critical" for s in snaps))
        self.assertEqual(snaps[-1]["status"], "warning")
        self.assertEqual(snaps[-1]["status_reason"], "sensor fault")
        self.assertFalse(any(c["alert"] for c in snaps[-1]["components"].values()))
        self.assertIsNone(eng.forecast("bearing")["rul_h"])

    def test_sensor_stuck_and_dropout_hold_health_and_mask_residuals(self) -> None:
        for kind in ("stuck", "dropout"):
            eng, snaps = self._run_sensor_scenario(kind, ticks=40)
            self.assertTrue(all(s["status"] != "critical" for s in snaps))
            self.assertEqual(snaps[-1]["status"], "warning")
            self.assertEqual(snaps[-1]["status_reason"], "sensor fault")
            self.assertFalse(any(c["alert"] for c in snaps[-1]["components"].values()))
            self.assertGreaterEqual(min(c["health"] for c in snaps[-1]["components"].values()), 90.0)
            self.assertIsNone(eng.forecast("bearing")["rul_h"])

    def test_single_sensor_component_holds_last_good_health_as_reduced_when_masked(self) -> None:
        from copy import deepcopy
        from twinforge import Engine
        from twinforge.profile import load_profile

        profile = deepcopy(load_profile())
        # Configure a component depending strictly on a single signal to verify hold + 'reduced' quality
        profile["components"]["mechanical_seal"]["signals"] = ["seal_leakage"]
        eng = Engine(profile=profile)
        rng = np.random.default_rng(42)
        ts0 = datetime(2027, 1, 1, tzinfo=timezone.utc)
        ticks, sp = 50, 30
        total = ticks * sp
        t_h = np.arange(1, total + 1, dtype=float) / 60.0
        load = np.clip(0.75 + 0.30 * np.sin(2.0 * np.pi * t_h / 24.0) + rng.normal(0.0, 0.03, total), 0.2, 1.45)
        amb = 28.0 + 8.0 * np.sin(2.0 * np.pi * (t_h - 3.0) / 24.0) + rng.normal(0.0, 0.3, total)
        sigs = simulate_healthy_pump_signals(load, amb, rng)
        sigs["seal_leakage"] = sigs["seal_leakage"] + 0.35 * t_h

        snaps = []
        for tick in range(ticks):
            rows = [
                {
                    "timestamp": (ts0 + timedelta(seconds=60 * (i + 1))).isoformat(),
                    "load": float(load[i]),
                    "ambient_temp": float(amb[i]),
                    **{k: float(sigs[k][i]) for k in sigs},
                }
                for i in range(tick * sp, (tick + 1) * sp)
            ]
            snaps.append(eng.ingest(rows))

        seal = snaps[-1]["components"]["mechanical_seal"]
        self.assertEqual(seal["data_quality"], "reduced")
        self.assertFalse(seal["alert"])
        self.assertGreaterEqual(seal["health"], 95.0)
        self.assertIsNone(eng.forecast("mechanical_seal")["rul_h"])

    def test_bearing_wear_with_drifting_unrelated_sensor_still_alerts_bearing(self) -> None:
        eng = make_engine()
        rng = np.random.default_rng(42)
        ts0 = datetime(2027, 1, 1, tzinfo=timezone.utc)
        ticks, sp = 60, 30
        total = ticks * sp
        t_h = np.arange(1, total + 1, dtype=float) / 60.0
        load = np.clip(0.75 + 0.30 * np.sin(2.0 * np.pi * t_h / 24.0) + rng.normal(0.0, 0.03, total), 0.2, 1.45)
        amb = 28.0 + 8.0 * np.sin(2.0 * np.pi * (t_h - 3.0) / 24.0) + rng.normal(0.0, 0.3, total)
        sigs = simulate_healthy_pump_signals(load, amb, rng)
        dmg = degradation_curve(t_h, onset_h=4.0, fail_h=30.0, shape="power", exponent=1.4)
        sigs = apply_pump_fault_effects(sigs, "bearing_wear", dmg, rng)
        # Inject an unrelated sensor drift simultaneously on seal_leakage
        sigs["seal_leakage"] = sigs["seal_leakage"] + 0.04 * t_h

        snaps = []
        for tick in range(ticks):
            rows = [
                {
                    "timestamp": (ts0 + timedelta(seconds=60 * (i + 1))).isoformat(),
                    "load": float(load[i]),
                    "ambient_temp": float(amb[i]),
                    **{k: float(sigs[k][i]) for k in sigs},
                }
                for i in range(tick * sp, (tick + 1) * sp)
            ]
            snaps.append(eng.ingest(rows))

        last = snaps[-1]
        self.assertTrue(last["components"]["bearing"]["alert"])
        dx = eng.diagnose()
        self.assertEqual(dx["status"], "alert")
        self.assertEqual(dx["likely_failure_mode"], "bearing_wear")
        self.assertIn("seal_leakage", dx["faulty_sensors"])

    def test_mask_residuals_zeros_out_faulty_columns_in_score_and_index(self) -> None:
        from twinforge.profile import load_profile

        profile = load_profile()
        sigs = [s for s in profile["signals"] if s not in profile["context"]]
        resid = pd.DataFrame(0.0, index=range(50), columns=sigs)
        resid["bearing_temp"] = 12.0
        sigma = {s: 1.0 for s in sigs}

        unmasked_idx = degradation_index(resid, profile)
        masked_idx = degradation_index(resid, profile, masked_signals=["bearing_temp"])
        self.assertGreater(float(unmasked_idx["bearing"].iloc[-1]), 0.5)
        self.assertEqual(float(masked_idx["bearing"].iloc[-1]), 0.0)

        masked_scores = score(resid, sigma, profile, masked_signals=["bearing_temp"])
        masked_alerts = alerts(masked_scores, profile)
        self.assertFalse(bool(masked_alerts["bearing"].iloc[-1]))

    def test_opposite_sign_peer_does_not_corroborate_drift(self) -> None:
        res = classify_sensor_vs_asset(
            {"bearing_temp": 2.4, "vibration": -1.4},
            quality_flags={"bearing_temp": "ok", "vibration": "ok"},
            z_threshold=2.0,
        )
        self.assertEqual(res["classification"], "sensor_fault")
        self.assertEqual(res["faulty_sensors"], ["bearing_temp"])

    def test_drift_on_every_sensor_produces_zero_asset_alarms(self) -> None:
        from twinforge import Engine
        from twinforge.profile import load_profile
        from twinforge.simulate import generate_pump, inject_sensor_disruption

        prof = load_profile()
        eng = Engine(profile=prof)
        for sig in prof["signals"]:
            if sig in prof["context"]:
                continue
            df, _ = generate_pump(hours=30.0, seed=201, fault=None)
            mag = 14.0 if ("temp" in sig or "flow" in sig or "rpm" in sig) else (6.0 if ("pressure" in sig or "current" in sig or "vibration" in sig) else 10.0)
            df_d, _ = inject_sensor_disruption(df, "drift", sig, start_idx=240, drift_total=mag)
            eng.reset()
            for i in range(0, len(df_d), 30):
                snap = eng.ingest(df_d.iloc[i : i + 30].to_dict("records"))
                dx = eng.diagnose()
                self.assertFalse(
                    any(c["alert"] for c in snap["components"].values()),
                    f"False component alert under drift on {sig}",
                )
                self.assertNotEqual(dx.get("status"), "alert", f"False asset diagnosis under drift on {sig}")

    def test_real_single_signal_led_coupling_looseness_is_not_suppressed(self) -> None:
        from twinforge import Engine
        from twinforge.profile import load_profile
        from twinforge.simulate import generate_pump
        from twinforge.evaluate import detection

        prof = load_profile()
        eng = Engine(profile=prof)
        df, truth = generate_pump(hours=72.0, seed=208, fault="coupling_looseness", onset_h=24.0, fail_h=66.0)
        seq = []
        for i in range(0, len(df), 15):
            snap = eng.ingest(df.iloc[i : i + 15].to_dict("records"))
            seq.extend([snap["components"]["coupling"]["alert"]] * 15)
        det = detection(seq, truth["damage"] > 0.05)
        self.assertGreaterEqual(det["recall"], 0.80)
        self.assertEqual(eng.diagnose().get("likely_failure_mode"), "coupling_looseness")


if __name__ == "__main__":
    unittest.main()
