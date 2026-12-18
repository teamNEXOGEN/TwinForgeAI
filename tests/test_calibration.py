"""Tests for probability calibration metrics and RiskCalibrator."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.evaluate import brier_score, calibration_summary, expected_calibration_error
from twinforge.predict import RiskCalibrator


class TestCalibration(unittest.TestCase):
    def test_brier_ece_and_calibrators(self) -> None:
        probs = [0.1, 0.2, 0.8, 0.9]
        outcomes = [0, 0, 1, 1]
        self.assertLess(brier_score(probs, outcomes), 0.05)
        self.assertGreaterEqual(expected_calibration_error(probs, outcomes, n_bins=5), 0.0)
        summary = calibration_summary(probs, outcomes, n_bins=5)
        self.assertEqual(summary["count"], 4)

        iso = RiskCalibrator("isotonic").fit(probs, outcomes)
        self.assertGreaterEqual(iso.calibrate(0.85), iso.calibrate(0.15))

        platt = RiskCalibrator("platt").fit(probs, outcomes)
        self.assertGreaterEqual(platt.calibrate(0.85), platt.calibrate(0.15))


if __name__ == "__main__":
    unittest.main()
