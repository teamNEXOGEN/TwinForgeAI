"""Tests verifying pump failure signature localization rules."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.anomaly import match_failure_modes


class TestFailureSignatures(unittest.TestCase):
    def test_failure_mode_signature_mapping(self) -> None:
        cases = [
            ({"vibration": 5.0, "bearing_temp": 4.5, "rpm": 0.1, "suction_pressure": 0.0}, "bearing_wear", "bearing"),
            ({"suction_pressure": -5.0, "vibration": 4.2, "flow_rate": -3.5, "discharge_pressure": -3.2}, "cavitation", "impeller"),
            ({"motor_temp": 5.2, "motor_current": 4.1}, "overheating", "motor"),
            ({"seal_leakage": 6.0, "discharge_pressure": -2.5, "flow_rate": -2.3}, "seal_leakage", "mechanical_seal"),
        ]
        for z_map, exp_mode, exp_comp in cases:
            matches = match_failure_modes(z_map)
            self.assertTrue(len(matches) > 0)
            self.assertEqual(matches[0]["failure_mode"], exp_mode)
            self.assertEqual(matches[0]["likely_component"], exp_comp)


if __name__ == "__main__":
    unittest.main()
