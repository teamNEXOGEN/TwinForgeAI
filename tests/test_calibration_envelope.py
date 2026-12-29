"""Tests for asset calibration gating, metadata recording, and calibrated envelope checks."""

from __future__ import annotations

import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from twinforge import CalibrationError, Engine
from twinforge.profile import load_profile
from twinforge.simulate import generate_pump, generate_pump_ood, inject_sensor_disruption


class TestCalibrationAndEnvelope(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = load_profile()

    def test_healthy_calibration_records_metadata_and_envelope_bounds(self) -> None:
        df_h, _ = generate_pump(hours=24.0, seed=11, fault=None)
        eng = Engine(profile=self.profile)
        self.assertFalse(eng.calibration_status()["calibrated"])

        meta = eng.calibrate(df_h, min_samples=120, min_load_span=0.08)
        self.assertTrue(meta["calibrated"])
        self.assertIsNotNone(meta["calibrated_at"])
        self.assertEqual(meta["sample_count"], len(df_h))
        self.assertEqual(len(meta["load_range"]), 2)
        self.assertEqual(len(meta["ambient_range"]), 2)
        self.assertLess(meta["load_range"][0], meta["load_range"][1])
        self.assertLess(meta["ambient_range"][0], meta["ambient_range"][1])

        snap = eng.ingest(df_h.iloc[:30].to_dict("records"))
        self.assertTrue(snap["calibrated"])
        self.assertFalse(snap["outside_calibrated_envelope"])
        self.assertEqual(snap["envelope_warnings"], [])

    def test_refuses_calibration_on_active_fault_with_clear_reason(self) -> None:
        df_fault, _ = generate_pump(
            hours=36.0, seed=21, fault="bearing_wear", onset_h=4.0, fail_h=36.0
        )
        eng = Engine(profile=self.profile)
        with self.assertRaises(CalibrationError) as ctx:
            eng.calibrate(df_fault, min_samples=120, min_load_span=0.05)
        msg = str(ctx.exception).lower()
        self.assertIn("refus", msg)
        self.assertTrue(any(tok in msg for tok in ("drift", "stationar", "threshold", "fault")))
        self.assertFalse(eng.calibration_status()["calibrated"])

    def test_refuses_calibration_on_sensor_faults(self) -> None:
        df_base, _ = generate_pump(hours=24.0, seed=31, fault=None)

        df_stuck, _ = inject_sensor_disruption(df_base.copy(), "stuck", "vibration", start_idx=100, end_idx=900)
        with self.assertRaises(CalibrationError) as ctx_stuck:
            Engine(profile=self.profile).calibrate(df_stuck, min_samples=120, min_load_span=0.05)
        self.assertIn("stuck", str(ctx_stuck.exception).lower())

        df_drop, _ = inject_sensor_disruption(df_base.copy(), "dropout", "flow_rate", start_idx=100, end_idx=700)
        with self.assertRaises(CalibrationError) as ctx_drop:
            Engine(profile=self.profile).calibrate(df_drop, min_samples=120, min_load_span=0.05)
        self.assertIn("missing", str(ctx_drop.exception).lower())

        df_drift, _ = inject_sensor_disruption(
            df_base.copy(), "drift", "bearing_temp", start_idx=100, drift_total=14.0
        )
        with self.assertRaises(CalibrationError) as ctx_drift:
            Engine(profile=self.profile).calibrate(df_drift, min_samples=120, min_load_span=0.05)
        self.assertTrue(any(tok in str(ctx_drift.exception).lower() for tok in ("drift", "stationar")))

    def test_refuses_calibration_on_insufficient_samples_or_load_coverage(self) -> None:
        df_short, _ = generate_pump(hours=1.0, seed=41, fault=None)
        with self.assertRaises(CalibrationError) as ctx_len:
            Engine(profile=self.profile).calibrate(df_short, min_samples=120)
        self.assertIn("samples", str(ctx_len.exception).lower())

        df_flat, _ = generate_pump(hours=12.0, seed=42, fault=None, load_mean=0.75, load_amp=0.005)
        with self.assertRaises(CalibrationError) as ctx_span:
            Engine(profile=self.profile).calibrate(df_flat, min_samples=120, min_load_span=0.25)
        self.assertIn("load", str(ctx_span.exception).lower())

    def test_stationary_sensor_bias_ood_calibrates_and_checks_envelope(self) -> None:
        df_bias_cal, _ = generate_pump_ood("sensor_bias", hours=36.0, seed=51, fault=None)
        eng = Engine(profile=self.profile)
        meta = eng.calibrate(df_bias_cal, min_samples=120, min_load_span=0.05)
        self.assertTrue(meta["calibrated"])

        # Live row outside both calibrated load and ambient bounds
        sample = df_bias_cal.iloc[-1].to_dict()
        sample["timestamp"] = pd.Timestamp(sample["timestamp"]) + pd.Timedelta(minutes=1)
        sample["load"] = float(meta["load_range"][1]) + 0.35
        sample["ambient_temp"] = float(meta["ambient_range"][1]) + 15.0
        snap = eng.ingest([sample])
        self.assertTrue(snap["outside_calibrated_envelope"])
        self.assertGreaterEqual(len(snap["envelope_warnings"]), 2)
        joined = " ".join(snap["envelope_warnings"]).lower()
        self.assertIn("load", joined)
        self.assertIn("ambient", joined)


if __name__ == "__main__":
    unittest.main()
