"""Unit tests for out-of-envelope score, validation-fitted widening, lower bound/trend, and unreliable RUL gating."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.predict import (
    RULForecaster,
    compute_out_of_envelope_score,
    fit_validation_widening_rule,
    widening_multiplier,
)
from twinforge.predict.forecaster import PUMP_COMPONENT_INDEX, extract_rul_features


class TestEnvelopeRul(unittest.TestCase):
    def test_out_of_envelope_score_tracks_load_ambient_noise_and_horizon(self) -> None:
        base_env = {
            "load_range": [0.35, 1.25],
            "ambient_range": [16.0, 40.0],
            "train_max_horizon_h": 40.0,
            "train_index_noise_ref": 0.0075,
            "train_signal_sigma_ref": {"vibration": 0.08, "bearing_temp": 0.45},
        }
        in_env = compute_out_of_envelope_score(
            load_values=np.full(30, 0.80),
            ambient_values=np.full(30, 28.0),
            signal_noise={"vibration": 0.08, "bearing_temp": 0.45},
            missing_signal_frac=0.0,
            resid_std=0.007,
            reversal_fraction=0.0,
            rate_per_h=0.03,
            kf_rate_std=0.005,
            horizon_est_h=22.0,
            training_envelope=base_env,
        )
        self.assertLess(in_env["score"], 0.15)
        self.assertFalse(in_env["horizon_beyond_training"])

        shifted = compute_out_of_envelope_score(
            load_values=np.full(30, 1.48),
            ambient_values=np.full(30, 49.0),
            signal_noise={"vibration": 0.24, "bearing_temp": 1.10},
            missing_signal_frac=0.40,
            resid_std=0.025,
            reversal_fraction=0.35,
            rate_per_h=0.005,
            kf_rate_std=0.004,
            horizon_est_h=90.0,
            training_envelope=base_env,
        )
        self.assertGreater(shifted["load_score"], 0.3)
        self.assertGreater(shifted["ambient_score"], 0.3)
        self.assertGreater(shifted["noise_score"], 0.5)
        self.assertGreater(shifted["horizon_score"], 0.5)
        self.assertTrue(shifted["horizon_beyond_training"])
        self.assertGreater(shifted["score"], 1.2)
        self.assertGreaterEqual(len(shifted["factors"]), 3)

    def test_validation_fitted_widening_and_display_modes(self) -> None:
        rng = np.random.default_rng(17)
        X_rows, y_vals = [], []
        for comp in ("bearing", "motor"):
            for _ in range(18):
                slope = rng.uniform(0.02, 0.04)
                series = np.clip(np.arange(180) * (slope / 60.0) + rng.normal(0.0, 0.004, 180), 0.0, 1.4)
                X_rows.append(extract_rul_features(series, sample_seconds=60.0, component=comp))
                y_vals.append(max(0.0, (1.0 - series[-1]) / slope + rng.normal(0.0, 1.2)))
        X = np.vstack(X_rows)
        y = np.asarray(y_vals, dtype=float)

        val_scores = np.concatenate([np.full(18, 0.08), np.linspace(0.30, 1.90, len(y) - 18)])
        req_mults = np.where(val_scores > 0.3, 1.0 + 1.8 * (val_scores - 0.2), 1.0)
        rule = fit_validation_widening_rule(val_scores, req_mults, confidence=0.92)
        self.assertGreater(widening_multiplier(0.90, rule), widening_multiplier(0.10, rule))

        fc = RULForecaster(confidence=0.92, horizon_h=24.0, random_state=7).fit(
            X, y, X_val=X, y_rul_val=y,
            training_envelope={
                "load_range": [0.35, 1.25],
                "ambient_range": [16.0, 40.0],
                "train_max_horizon_h": 36.0,
                "train_index_noise_ref": 0.007,
                "train_signal_sigma_ref": {"vibration": 0.08, "bearing_temp": 0.45},
            },
            X_val_stress=X,
            y_val_stress=y,
            val_env_scores=val_scores,
            val_reliability_scores=val_scores,
        )

        # 1. Moderate out-of-envelope widens bounds cleanly
        ramp = np.linspace(0.10, 0.60, 180)
        p_in = fc.predict(
            ramp,
            component="bearing",
            context_info={"load_values": np.full(30, 0.80), "ambient_values": np.full(30, 28.0)},
        )
        p_mod = fc.predict(
            ramp,
            component="bearing",
            context_info={
                "load_values": np.full(30, 1.38),
                "ambient_values": np.full(30, 44.0),
                "signal_noise": {"vibration": 0.16, "bearing_temp": 0.90},
            },
        )
        self.assertEqual(p_mod["rul_display_mode"], "point")
        self.assertGreater(p_mod["widening_factor"], p_in["widening_factor"])
        self.assertGreater(p_mod["rul_high_h"] - p_mod["rul_low_h"], p_in["rul_high_h"] - p_in["rul_low_h"])

        # 2. Severely out-of-envelope returns withheld ("RUL not reliable")
        p_bad = fc.predict(
            ramp,
            component="bearing",
            context_info={
                "load_values": np.full(30, float("nan")),
                "ambient_values": np.full(30, 58.0),
                "signal_noise": {"vibration": 0.40, "bearing_temp": 2.0},
                "missing_signal_frac": 0.6,
            },
        )
        self.assertEqual(p_bad["rul_display_mode"], "withheld")
        self.assertFalse(p_bad["rul_reliable"])
        self.assertEqual(p_bad["reason"], "not_reliable")
        self.assertIsNone(p_bad["rul_h"])

        # 3. Very slow long-horizon trajectory beyond training range emits lower_bound or trend instead of point
        slow_ramp = np.linspace(0.12, 0.22, 600)
        p_long = fc.predict(
            slow_ramp,
            sample_seconds=60.0,
            component="bearing",
            context_info={"load_values": np.full(30, 0.80), "ambient_values": np.full(30, 28.0)},
        )
        self.assertIn(p_long["rul_display_mode"], ("lower_bound", "trend"))
        self.assertEqual(p_long["reason"], "beyond_training_range")
        self.assertIsNone(p_long["rul_h"])
        self.assertIsNone(p_long["rul_high_h"])
        if p_long["rul_display_mode"] == "lower_bound":
            self.assertGreater(p_long["rul_low_h"], 0.0)


if __name__ == "__main__":
    unittest.main()
