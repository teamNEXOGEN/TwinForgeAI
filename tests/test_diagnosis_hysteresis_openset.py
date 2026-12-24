"""Tests for diagnosis hysteresis, classifier probability calibration, top-3 candidates, and Mahalanobis open-set detection."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge import Engine
from twinforge.anomaly import DiagnosisHysteresis, PumpFaultClassifier, diagnose_fault
from twinforge.profile import load_profile
from twinforge.simulate import PUMP_FAULT_MODES, generate_pump


class TestDiagnosisHysteresisCalibrationOpenSet(unittest.TestCase):
    def test_zero_mode_flips_in_first_20_ticks_and_delay_within_5_ticks(self) -> None:
        eng = Engine()
        for mode in PUMP_FAULT_MODES:
            eng.reset()
            df, _ = generate_pump(hours=36.0, seed=201, fault=mode, onset_h=6.0, fail_h=30.0)
            hyst_modes: list[tuple[int, str]] = []
            raw_modes: list[tuple[int, str]] = []
            last_top3: list[dict] = []

            for tick in range(1, 50):
                part = df.iloc[(tick - 1) * 30 : tick * 30]
                eng.ingest(part.to_dict("records"))
                dx = eng.latest_diagnosis or {}
                if dx.get("status") in ("alert", "sensor_fault") and dx.get("likely_failure_mode"):
                    hyst_modes.append((tick, str(dx["likely_failure_mode"])))
                    last_top3 = list(dx.get("top3_candidates") or dx.get("failure_candidates") or [])

                raw_snap = eng.state.snapshot()
                active = [c for c, s in raw_snap["components"].items() if s["alert"]]
                raw_dx = diagnose_fault(
                    active_components=active,
                    signed_z=eng.latest_signed_z,
                    profile=eng.profile,
                    quality_flags=eng.latest_flags,
                    classifier=eng.fault_classifier,
                    z_std=eng.latest_z_std,
                    drift_signals=eng.latest_drift_signals,
                    hysteresis=None,
                )
                if raw_dx.get("status") == "alert" and raw_dx.get("likely_failure_mode"):
                    raw_modes.append((tick, str(raw_dx["likely_failure_mode"])))

            first20 = [m for _, m in hyst_modes[:20]]
            flips = sum(1 for a, b in zip(first20, first20[1:]) if a != b)
            self.assertEqual(flips, 0, f"{mode} had flips in first 20 ticks: {hyst_modes[:20]}")
            self.assertEqual(first20[0], mode, f"{mode} first diagnosis was {first20[0]} instead of {mode}")

            # Verify <= 5 ticks delay compared to raw first correct diagnosis
            t_raw = next((t for t, m in raw_modes if m == mode), None)
            t_hyst = next((t for t, m in hyst_modes if m == mode), None)
            self.assertIsNotNone(t_hyst)
            if t_raw is not None:
                self.assertLessEqual(t_hyst - t_raw, 5, f"{mode} delayed by {t_hyst - t_raw} ticks")

            # Verify top-3 candidates with probabilities are returned
            self.assertEqual(len(last_top3), 3, f"{mode} did not output top-3 candidates")
            self.assertGreater(last_top3[0]["confidence"], 0.0)

    def test_hysteresis_requires_consecutive_ticks_or_posterior_margin(self) -> None:
        hyst = DiagnosisHysteresis(confirm_ticks=2, switch_ticks=4, switch_margin=0.40, strong_posterior=0.80)
        profile = load_profile()

        def _mk_raw(mode: str, p_main: float, p_alt: float, alt_mode: str) -> dict:
            cands = [
                {"failure_mode": mode, "likely_component": "bearing", "confidence": p_main, "matched_signals": ["vibration", "bearing_temp"]},
                {"failure_mode": alt_mode, "likely_component": "shaft", "confidence": p_alt, "matched_signals": ["vibration"]},
            ]
            return {
                "status": "alert",
                "likely_source": "bearing",
                "likely_failure_mode": mode,
                "failure_candidates": cands,
                "top3_candidates": cands,
                "ml_probabilities": {mode: p_main, alt_mode: p_alt},
                "_has_active_signals": True,
            }

        # Lock into bearing_wear over 2 ticks
        r1 = hyst.apply(_mk_raw("bearing_wear", 0.70, 0.20, "shaft_misalignment"))
        self.assertIsNone(r1["likely_failure_mode"])
        r2 = hyst.apply(_mk_raw("bearing_wear", 0.72, 0.20, "shaft_misalignment"))
        self.assertEqual(r2["likely_failure_mode"], "bearing_wear")

        # 2 ticks of weak challenger below margin (< 0.40) and below switch_ticks (4) -> held!
        r3 = hyst.apply(_mk_raw("shaft_misalignment", 0.55, 0.40, "bearing_wear"))
        r4 = hyst.apply(_mk_raw("shaft_misalignment", 0.56, 0.40, "bearing_wear"))
        self.assertEqual(r3["likely_failure_mode"], "bearing_wear")
        self.assertEqual(r4["likely_failure_mode"], "bearing_wear")

        # Strong margin override >= 0.40 with ml >= 0.80 held for 3 consecutive ticks switches
        r5 = hyst.apply(_mk_raw("shaft_misalignment", 0.90, 0.08, "bearing_wear"))
        r6 = hyst.apply(_mk_raw("shaft_misalignment", 0.91, 0.07, "bearing_wear"))
        r7 = hyst.apply(_mk_raw("shaft_misalignment", 0.92, 0.06, "bearing_wear"))
        self.assertEqual(r7["likely_failure_mode"], "shaft_misalignment")
        self.assertIsNotNone(profile)

    def test_classifier_calibrated_probabilities_and_brier_score(self) -> None:
        clf = PumpFaultClassifier.load(ROOT / "models")
        self.assertIsNotNone(clf)
        assert clf is not None
        cal = clf.calibration_metrics_
        self.assertEqual(cal.get("method"), "temperature_scaling")
        self.assertIn("multiclass_brier_calibrated", cal)
        self.assertIn("top_class_brier_calibrated", cal)
        self.assertLessEqual(cal["multiclass_brier_calibrated"], cal["multiclass_brier_raw"])
        self.assertLess(cal["top_class_brier_calibrated"], 0.05)

    def test_open_set_mahalanobis_returns_unknown_fault_with_nearest_candidates(self) -> None:
        profile = load_profile()
        clf = PumpFaultClassifier.load(ROOT / "models")
        self.assertIsNotNone(clf)
        assert clf is not None

        # Known fault (bearing_wear) is in-distribution
        known_z = {
            "vibration": 6.5,
            "bearing_temp": 5.8,
            "motor_temp": 0.1,
            "suction_pressure": 0.0,
            "discharge_pressure": -0.1,
            "flow_rate": 0.1,
            "rpm": -0.1,
            "motor_current": 0.2,
            "seal_leakage": 0.0,
        }
        known_dx = diagnose_fault(
            active_components=["bearing"],
            signed_z=known_z,
            profile=profile,
            quality_flags={s: "ok" for s in known_z},
            classifier=clf,
        )
        self.assertFalse(known_dx.get("open_set"))
        self.assertEqual(known_dx.get("likely_failure_mode"), "bearing_wear")

        # Synthetic unseen fault signature (opposite sign across hydraulics + electronics)
        unseen_z = {
            "vibration": -6.0,
            "bearing_temp": -5.5,
            "motor_temp": -6.2,
            "suction_pressure": 5.8,
            "discharge_pressure": 6.1,
            "flow_rate": 5.4,
            "rpm": 4.2,
            "motor_current": -5.1,
            "seal_leakage": -2.0,
        }
        unseen_dx = diagnose_fault(
            active_components=["bearing", "impeller"],
            signed_z=unseen_z,
            profile=profile,
            quality_flags={s: "ok" for s in unseen_z},
            classifier=clf,
        )
        self.assertTrue(unseen_dx.get("open_set"))
        self.assertEqual(unseen_dx.get("likely_failure_mode"), "unknown_fault")
        self.assertGreater(unseen_dx["mahalanobis_min_distance"], unseen_dx["mahalanobis_threshold"])
        self.assertEqual(len(unseen_dx["top3_candidates"]), 3)


if __name__ == "__main__":
    unittest.main()
