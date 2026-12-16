"""Tests for centrifugal pump affinity-law and flow-pressure equations."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.simulate import (
    PumpParameters,
    affinity_discharge_pressure,
    affinity_flow,
    affinity_hydraulic_power_kw,
)


class TestPumpModel(unittest.TestCase):
    def test_affinity_laws_scaling(self) -> None:
        p = PumpParameters()
        q1 = affinity_flow(1000.0, 1.0, p)
        q2 = affinity_flow(1500.0, 1.0, p)
        self.assertAlmostEqual(q2 / q1, 1.5, places=6)

        dp1 = affinity_discharge_pressure(1000.0, q1, 2.0, p) - 2.0
        dp2 = affinity_discharge_pressure(1500.0, q2, 2.0, p) - 2.0
        self.assertAlmostEqual(dp2 / dp1, 1.5 ** 2, places=5)

        pw1 = affinity_hydraulic_power_kw(q1, dp1)
        pw2 = affinity_hydraulic_power_kw(q2, dp2)
        self.assertAlmostEqual(pw2 / pw1, 1.5 ** 3, places=5)


if __name__ == "__main__":
    unittest.main()
