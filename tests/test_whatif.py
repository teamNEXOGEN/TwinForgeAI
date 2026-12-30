"""Tests for what-if scenario projection and comparison."""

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
from twinforge.whatif import (
    compare_scenarios,
    mc_failure_probability_before,
    run,
    run_sensitivity,
    simulate_counterfactual,
)


class TestWhatIf(unittest.TestCase):
    def test_whatif_run_and_compare_leave_snapshot_untouched(self) -> None:
        profile = load_profile()
        healthy, _ = generate_pump(hours=12, seed=1)
        baseline = Baseline().fit(healthy, profile)
        snapshot = {
            "load": 0.85,
            "ambient": 28.0,
            "components": {"bearing": {"index": 0.4, "health": 60.0}},
        }
        before = repr(snapshot)
        cmp = compare_scenarios(
            snapshot,
            component="bearing",
            rate_per_h=0.02,
            baseline=baseline,
            profile=profile,
            scenarios={
                "surge": {"load_factor": 1.3},
                "repair": {"repair_at_h": 10},
            },
        )
        self.assertEqual(repr(snapshot), before)
        self.assertGreater(cmp["scenarios"]["surge"]["peak_index"], cmp["baseline"]["peak_index"])
        self.assertLessEqual(cmp["scenarios"]["repair"]["index_path"][-1], 0.05)

    def test_mc_probability_and_sensitivity_band(self) -> None:
        profile = load_profile()
        healthy, _ = generate_pump(hours=12, seed=1)
        baseline = Baseline().fit(healthy, profile)
        snapshot = {
            "load": 0.85,
            "ambient": 28.0,
            "components": {"bearing": {"index": 0.4, "health": 60.0}},
        }
        p12 = mc_failure_probability_before(
            12.0, current_index=0.4, rate_per_h=0.02, rul_h=30.0, rul_low_h=22.0, rul_high_h=40.0
        )
        p36 = mc_failure_probability_before(
            36.0, current_index=0.4, rate_per_h=0.02, rul_h=30.0, rul_low_h=22.0, rul_high_h=40.0
        )
        self.assertLess(p12, p36)
        self.assertGreater(p36, 0.5)

        sens = run_sensitivity(
            snapshot,
            component="bearing",
            rate_per_h=0.02,
            baseline=baseline,
            profile=profile,
            load_factor=1.25,
            ambient_delta=10.0,
            rul_h=30.0,
            rul_low_h=22.0,
            rul_high_h=40.0,
        )
        self.assertEqual(len(sens["cases"]), 9)
        self.assertEqual(sens["load_exponents"], [2.0, 3.0, 4.0])
        self.assertEqual(sens["ambient_rates_per_degC"], [0.01, 0.02, 0.03])
        self.assertLessEqual(sens["risk"]["min"], sens["risk"]["baseline"])
        self.assertLessEqual(sens["risk"]["baseline"], sens["risk"]["max"])

        sim = simulate_counterfactual(
            snapshot,
            component="bearing",
            rate_per_h=0.02,
            baseline=baseline,
            profile=profile,
            load_delta_pct=25.0,
            ambient_delta_c=10.0,
            extra_damage_pct=10.0,
            rul_h=30.0,
            rul_low_h=22.0,
            rul_high_h=40.0,
        )
        self.assertIn("sensitivity_band", sim)
        self.assertTrue(any("Monte Carlo" in a for a in sim["assumptions"]))
        self.assertEqual(len(sim["trajectory"]), 15)


if __name__ == "__main__":
    unittest.main()
