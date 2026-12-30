"""Tests for A3 what-if levers: load, temperature, degradation, and repair time."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.profile import load_profile
from twinforge.simulate import generate_pump
from twinforge.state import Baseline
from twinforge.whatif import run, validate_levers


class TestWhatIfLevers(unittest.TestCase):
    def test_load_temperature_degradation_and_bounds(self) -> None:
        profile = load_profile()
        healthy, _ = generate_pump(hours=12, seed=1)
        baseline = Baseline().fit(healthy, profile)
        snap = {"load": 0.8, "ambient": 28.0, "components": {"bearing": {"index": 0.3, "health": 70.0}}}

        base = run(snap, "bearing", 0.02, baseline, profile)
        high_load = run(snap, "bearing", 0.02, baseline, profile, load_factor=1.4)
        high_temp = run(snap, "bearing", 0.02, baseline, profile, ambient_delta=15.0)
        extra_dmg = run(snap, "bearing", 0.02, baseline, profile, extra_damage=0.3)

        self.assertGreater(high_load["peak_index"], base["peak_index"])
        self.assertGreater(high_temp["peak_index"], base["peak_index"])
        self.assertGreater(extra_dmg["index_path"][0], base["index_path"][0])

        with self.assertRaises(ValueError):
            validate_levers(load_factor=2.5)
        with self.assertRaises(ValueError):
            validate_levers(ambient_delta=40.0)


if __name__ == "__main__":
    unittest.main()
