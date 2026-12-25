"""Tests for residual z-score anomaly detector, persistence, and upstream heuristic."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.anomaly import alerts, detect_spikes, diagnose, score
from twinforge.anomaly.detector import (
    calibrate_arl,
    causal_cusum,
    causal_ewma,
    causal_two_sided_cusum,
    chi2_threshold,
)
from twinforge.profile import load_profile
from twinforge.simulate import generate_pump
from twinforge.state.baseline import Baseline


class TestAnomaly(unittest.TestCase):
    def test_single_spike_ignored_but_persistent_fault_alarms(self) -> None:
        profile = load_profile()
        n = 50
        signals = [s for s in profile["signals"] if s not in profile["context"]]
        resid = pd.DataFrame(0.0, index=range(n), columns=signals)
        sigma = {s: 1.0 for s in signals}

        resid.loc[18, "motor_temp"] = 12.0  # single spike
        resid.loc[25:, "bearing_temp"] = 8.0  # persistent fault

        sc = score(resid, sigma, profile)
        al = alerts(sc, profile)
        self.assertFalse(al["motor"].any())
        self.assertTrue(bool(al["bearing"].iloc[-1]))

        sp = detect_spikes(resid, {"motor_temp": 5.0})
        self.assertTrue(bool(sp.loc[18, "motor_temp"]))

    def test_causal_cusum_and_ewma_detect_small_persistent_shifts(self) -> None:
        z = pd.DataFrame({"vibration": [0.0] * 40 + [1.4] * 40})
        ew = causal_ewma(z, alpha=0.15)
        cs2 = causal_two_sided_cusum(z, k=0.5, gain=0.14)
        self.assertEqual(float(ew["vibration"].iloc[39]), 0.0)
        self.assertGreater(float(ew["vibration"].iloc[-1]), 4.0)
        self.assertGreater(float(cs2["vibration"].iloc[-1]), 4.0)

        z_drift = pd.DataFrame({"vibration": [0.8] * 40 + [2.85] * 40})
        cs = causal_cusum(z_drift, k=0.5, baseline_slack=1.85, gain=0.25, cap=8.0)
        self.assertEqual(float(cs["vibration"].iloc[39]), 0.0)
        self.assertGreater(float(cs["vibration"].iloc[-1]), 3.5)

    def test_mahalanobis_precision_chi2_threshold_and_ablation_selector(self) -> None:
        profile = load_profile()
        b = Baseline.load(ROOT / "models")
        self.assertIsNotNone(b.precision_matrix)
        self.assertGreater(chi2_threshold(3, 3.0e-5), chi2_threshold(2, 3.0e-5))

        # Calibrate ARL on healthy telemetry residuals
        df_h, _ = generate_pump(hours=24, seed=101, fault=None)
        res_h = b.residuals(df_h)
        arl = calibrate_arl(
            res_h,
            b.sigma,
            profile,
            precision_matrix=b.precision_matrix,
            cov_signals=b.cov_signals,
            covariance_matrix=b.covariance_matrix,
            far_grid=(1.0e-4, 3.0e-5),
            alpha_grid=(0.15,),
            persist_grid=(4,),
        )
        self.assertEqual(arl["chosen"]["false_alarms"], 0)

        # Verify slow fault (coupling_looseness) is detected significantly faster than l2_legacy
        df_f, _ = generate_pump(hours=40, seed=208, fault="coupling_looseness", onset_h=16, fail_h=56)
        res_f = b.residuals(df_f)
        sc_new = score(
            res_f,
            b.sigma,
            profile,
            precision_matrix=b.precision_matrix,
            cov_signals=b.cov_signals,
            covariance_matrix=b.covariance_matrix,
            method="mahalanobis",
        )
        sc_old = score(res_f, b.sigma, profile, method="l2_legacy")
        al_new = alerts(sc_new, profile)["coupling"].to_numpy()
        al_old = alerts(sc_old, profile)["coupling"].to_numpy()
        self.assertTrue(al_new.any())
        if al_old.any():
            self.assertLess(int(np.argmax(al_new)), int(np.argmax(al_old)))

    def test_upstream_diagnose_prefers_root(self) -> None:
        profile = load_profile()
        self.assertEqual(diagnose(["bearing", "shaft", "motor"], profile), "motor")


if __name__ == "__main__":
    unittest.main()
