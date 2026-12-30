"""Tests for probability calibration metrics and RiskCalibrator."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import numpy as np

from twinforge.evaluate import brier_score, calibration_summary, expected_calibration_error
from twinforge.predict import ConformalRiskCalibrator, RiskCalibrator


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

    def test_conformal_risk_calibrator_per_component_monotonic_bounds(self) -> None:
        rng = np.random.default_rng(11)
        preds = rng.uniform(2.0, 50.0, 200)
        scales = np.full_like(preds, 3.0)
        true_rul = np.maximum(0.0, preds + rng.normal(0.0, 2.5, 200))
        cids = np.where(np.arange(200) < 120, 3, 4)
        cal = ConformalRiskCalibrator(shrinkage_k=25.0, min_comp_samples=20).fit(
            preds, scales, true_rul, horizon_h=24.0, component_ids=cids
        )
        p_near = cal.calibrate_probs(10.0, 3.0, horizon_h=24.0, component_ids=3)
        p_far = cal.calibrate_probs(40.0, 3.0, horizon_h=24.0, component_ids=3)
        self.assertGreater(p_near, p_far)
        p_mid, p_lo, p_hi = cal.predict_interval(24.0, 3.0, horizon_h=24.0, component_id=3)
        self.assertLessEqual(p_lo, p_mid)
        self.assertLessEqual(p_mid, p_hi)
        self.assertGreaterEqual(p_lo, 0.0)
        self.assertLessEqual(p_hi, 1.0)


if __name__ == "__main__":
    unittest.main()
