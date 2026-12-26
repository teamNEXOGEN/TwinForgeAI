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
    KalmanDegradationFilter,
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
        self.assertLessEqual(fc["rul_low_h"], fc["rul_p25_h"])
        self.assertLessEqual(fc["rul_p25_h"], fc["rul_h"])
        self.assertLessEqual(fc["rul_h"], fc["rul_high_h"])
        self.assertGreater(fc["rate_per_h"], 0.0)

        fc_flat = forecast(idx_df["motor"], profile)
        self.assertEqual(fc_flat["status"], "no_trend")
        self.assertEqual(fc_flat["reason"], "healthy")
        self.assertIsNone(fc_flat["rul_h"])

        # Elevated index with non-positive slope returns 'no_trend' and null RUL
        flat_high = pd.Series(np.full(120, 0.30), name="bearing")
        fc_stalled = forecast(flat_high, profile, use_pretrained=False)
        self.assertEqual(fc_stalled["status"], "no_trend")
        self.assertEqual(fc_stalled["reason"], "no_trend")
        self.assertIsNone(fc_stalled["rul_h"])

    def test_trajectory_band_and_health_conversion(self) -> None:
        self.assertEqual(health_from_index(0.25), 75.0)
        band = trajectory_band(0.3, 0.02, 0.01, 0.03, hours=12)
        self.assertEqual(len(band["median_path"]), 13)
        self.assertLessEqual(band["low_path"][-1], band["median_path"][-1])
        self.assertLessEqual(band["median_path"][-1], band["high_path"][-1])

    def test_cqr_forecaster_per_component_calibration_and_persistence(self) -> None:
        from tempfile import TemporaryDirectory
        from twinforge.predict.forecaster import (
            PUMP_COMPONENT_INDEX,
            RULForecaster,
            extract_rul_features,
        )

        rng = np.random.default_rng(123)
        X_rows, y_vals = [], []
        for comp, cid in [("bearing", PUMP_COMPONENT_INDEX["bearing"]), ("suction_line", PUMP_COMPONENT_INDEX["suction_line"])]:
            for rep in range(12):
                slope = rng.uniform(0.015, 0.03)
                series = np.clip(np.arange(180) * (slope / 60.0) + rng.normal(0.0, 0.005, 180), 0.0, 1.5)
                X_rows.append(extract_rul_features(series, sample_seconds=60.0, component=comp))
                y_vals.append(max(0.0, (1.0 - series[-1]) / slope + (4.0 if cid == 8 else 0.5) * rng.normal()))
        X = np.vstack(X_rows)
        y = np.asarray(y_vals, dtype=float)
        fc = RULForecaster(confidence=0.92, horizon_h=24.0, random_state=7).fit(X, y, X_val=X, y_rul_val=y)
        self.assertIn(PUMP_COMPONENT_INDEX["bearing"], fc.cqr_scale_by_comp)
        self.assertIn(PUMP_COMPONENT_INDEX["suction_line"], fc.cqr_scale_by_comp)

        with TemporaryDirectory() as tmp:
            fc.save(tmp)
            loaded = RULForecaster.load(tmp)
            self.assertEqual(loaded.cqr_scale_by_comp, fc.cqr_scale_by_comp)
            sample = np.linspace(0.1, 0.65, 120)
            p1 = fc.predict(sample, sample_seconds=60.0, component="suction_line")
            p2 = loaded.predict(sample, sample_seconds=60.0, component="suction_line")
            self.assertAlmostEqual(p1["rul_h"], p2["rul_h"], places=6)
            self.assertLessEqual(p2["rul_low_h"], p2["rul_h"])
            self.assertLessEqual(p2["rul_h"], p2["rul_high_h"])
            self.assertEqual(p2["reason"], "degrading")
            self.assertIsNotNone(p2["prior_rul"])

            healthy_pred = loaded.predict(np.full(120, 0.04), sample_seconds=60.0, component="bearing")
            self.assertEqual(healthy_pred["reason"], "healthy")
            self.assertIsNone(healthy_pred["rul_h"])
            self.assertIsNone(healthy_pred["rul_low_h"])
            self.assertIsNone(healthy_pred["rul_high_h"])

            flat_pred = loaded.predict(np.full(120, 0.28), sample_seconds=60.0, component="bearing")
            self.assertEqual(flat_pred["reason"], "no_trend")
            self.assertIsNone(flat_pred["rul_h"])
            self.assertIsNotNone(loaded.conformal_risk_calibrator)
            self.assertLessEqual(p2["rul_low_h"], p2["rul_p20_h"])
            self.assertLessEqual(p2["rul_p20_h"], p2["rul_h"])

    def test_kalman_degradation_filter_causality_and_rul(self) -> None:
        rng = np.random.default_rng(77)
        t_h = np.arange(300) / 60.0
        y = np.concatenate([np.zeros(90), np.linspace(0.0, 0.65, 210)]) + rng.normal(0.0, 0.008, 300)
        kf = KalmanDegradationFilter()
        full = kf.filter_series(y, sample_seconds=60.0)
        for pos in (95, 180, 299):
            prefix_state = kf.filter_last(y[: pos + 1], sample_seconds=60.0)
            self.assertAlmostEqual(prefix_state["level"], float(full["level"][pos]), places=12)
            self.assertAlmostEqual(prefix_state["rate_per_h"], float(full["rate_per_h"][pos]), places=12)

        rul = kf.predict_rul(y, sample_seconds=60.0, horizon_h=24.0)
        self.assertEqual(rul["reason"], "degrading")
        self.assertLessEqual(rul["rul_low_h"], rul["rul_p20_h"])
        self.assertLessEqual(rul["rul_p20_h"], rul["rul_h"])
        self.assertLessEqual(rul["rul_h"], rul["rul_high_h"])
        self.assertGreaterEqual(rul["risk_in_horizon"], 0.0)
        self.assertLessEqual(rul["risk_in_horizon"], 1.0)

        healthy_rul = kf.predict_rul(np.full(120, 0.03), sample_seconds=60.0)
        self.assertEqual(healthy_rul["reason"], "healthy")
        self.assertIsNone(healthy_rul["rul_h"])


if __name__ == "__main__":
    unittest.main()
