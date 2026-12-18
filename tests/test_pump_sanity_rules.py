"""Sanity rule tests: more load never slows damage, repair never raises index."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.profile import load_profile
from twinforge.simulate import degradation_curve, generate_pump
from twinforge.state import Baseline
from twinforge.whatif import run


class TestPumpSanityRules(unittest.TestCase):
    def test_more_load_never_slows_damage_and_repair_never_raises_index(self) -> None:
        profile = load_profile()
        healthy, _ = generate_pump(hours=12, seed=1)
        baseline = Baseline().fit(healthy, profile)

        # 1. Load-driven degradation sanity
        t = np.linspace(0.0, 10.0, 100)
        d_low = degradation_curve(t, 2.0, 8.0, shape="load_driven", load=np.full(100, 0.5))
        d_high = degradation_curve(t, 2.0, 8.0, shape="load_driven", load=np.full(100, 1.2))
        self.assertGreaterEqual(d_high[-1], d_low[-1])

        # 2. What-if load & repair sanity (both degraded and zero-index healthy component)
        snap_deg = {"load": 0.8, "ambient": 28.0, "components": {"bearing": {"index": 0.4, "health": 60.0}}}
        res_1 = run(snap_deg, "bearing", 0.02, baseline, profile, load_factor=1.0)
        res_2 = run(snap_deg, "bearing", 0.02, baseline, profile, load_factor=1.3)
        self.assertGreaterEqual(res_2["index_path"][-1], res_1["index_path"][-1])

        res_rep = run(snap_deg, "bearing", 0.02, baseline, profile, repair_at_h=6)
        self.assertLessEqual(res_rep["index_path"][-1], snap_deg["components"]["bearing"]["index"])

        snap_ok = {"load": 0.8, "ambient": 28.0, "components": {"bearing": {"index": 0.0, "health": 100.0}}}
        res_ok_rep = run(snap_ok, "bearing", 0.0, baseline, profile, repair_at_h=0)
        self.assertEqual(res_ok_rep["index_path"][-1], 0.0)


if __name__ == "__main__":
    unittest.main()
