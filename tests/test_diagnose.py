"""Tests for fault diagnosis combining failure modes, causal graph, and sensor checks."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.anomaly import diagnose_fault
from twinforge.profile import load_profile


class TestDiagnose(unittest.TestCase):
    def test_diagnose_fault_identifies_pump_modes_and_sensor_faults(self) -> None:
        profile = load_profile()
        res_bearing = diagnose_fault(
            active_components=["bearing", "coupling"],
            signed_z={"vibration": 5.5, "bearing_temp": 4.9, "rpm": 0.1},
            profile=profile,
            quality_flags={"vibration": "ok", "bearing_temp": "ok", "rpm": "ok"},
        )
        self.assertEqual(res_bearing["status"], "alert")
        self.assertEqual(res_bearing["likely_source"], "bearing")
        self.assertEqual(res_bearing["likely_failure_mode"], "bearing_wear")

        res_sensor = diagnose_fault(
            active_components=["bearing"],
            signed_z={"vibration": 0.1, "bearing_temp": 7.0},
            profile=profile,
            quality_flags={"vibration": "ok", "bearing_temp": "stuck"},
        )
        self.assertEqual(res_sensor["status"], "sensor_fault")
        self.assertIsNone(res_sensor["likely_source"])


if __name__ == "__main__":
    unittest.main()
