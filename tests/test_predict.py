"""Tests for degradation index, Theil-Sen RUL forecasting, risk, and uncertainty."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.predict import (
    degradation_index,
    forecast,
    health_from_index,
    trajectory_band,
)
from twinforge.profile import load_profile


class TestPredict(unittest.TestCase):
    def test_degrading_trend_produces_rul_and_flat_returns_no_trend(self) -> None:
        profile = load_profile()
        n = 300
        rng = np.random.default_rng(7)
        ramp = np.linspace(0.0, 0.7, n)
        signals = [s for s in profile["signals"] if s not in profile["context"]]
        resid = pd.DataFrame(0.0, index=range(n), columns=signals)
        resid["vibration"] = 3.0 * ramp + rng.normal(0.0, 0.02, n)
        resid["bearing_temp"] = 15.0 * ramp + rng.normal(0.0, 0.1, n)

        idx_df = degradation_index(resid, profile)
        fc = forecast(idx_df["bearing"], profile)
        self.assertEqual(fc["status"], "degrading")
        self.assertLessEqual(fc["rul_low_h"], fc["rul_h"])
        self.assertLessEqual(fc["rul_h"], fc["rul_high_h"])
        self.assertGreater(fc["rate_per_h"], 0.0)

        fc_flat = forecast(idx_df["motor"], profile)
        self.assertEqual(fc_flat["status"], "no_trend")
        self.assertIsNone(fc_flat["rul_h"])

    def test_trajectory_band_and_health_conversion(self) -> None:
        self.assertEqual(health_from_index(0.25), 75.0)
        band = trajectory_band(0.3, 0.02, 0.01, 0.03, hours=12)
        self.assertEqual(len(band["median_path"]), 13)
        self.assertLessEqual(band["low_path"][-1], band["median_path"][-1])
        self.assertLessEqual(band["median_path"][-1], band["high_path"][-1])


if __name__ == "__main__":
    unittest.main()
