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
from twinforge.anomaly.detector import causal_cusum
from twinforge.profile import load_profile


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

    def test_causal_cusum_detects_slow_incipient_drift_without_noise_trip(self) -> None:
        z = pd.DataFrame({"vibration": [0.8] * 40 + [2.85] * 40})
        cs = causal_cusum(z, k=0.5, baseline_slack=1.85, gain=0.25, cap=8.0)
        self.assertEqual(float(cs["vibration"].iloc[39]), 0.0)
        self.assertGreater(float(cs["vibration"].iloc[-1]), 3.5)

    def test_upstream_diagnose_prefers_root(self) -> None:
        profile = load_profile()
        self.assertEqual(diagnose(["bearing", "shaft", "motor"], profile), "motor")


if __name__ == "__main__":
    unittest.main()
