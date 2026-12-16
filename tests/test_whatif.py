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
from twinforge.whatif import compare_scenarios, run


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


if __name__ == "__main__":
    unittest.main()
