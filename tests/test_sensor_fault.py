"""Tests for sensor-fault vs. asset-fault separation."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.anomaly import classify_sensor_vs_asset, detect_sensor_drift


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


if __name__ == "__main__":
    unittest.main()
