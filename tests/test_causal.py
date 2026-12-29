"""Tests for causal fault tracing across the centrifugal pump dependency graph."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.anomaly import trace_causal_fault, upstream_components
from twinforge.profile import load_profile


class TestCausal(unittest.TestCase):
    def test_trace_reports_most_upstream_component(self) -> None:
        profile = load_profile()
        res = trace_causal_fault(["bearing", "shaft", "motor"], profile=profile)
        self.assertEqual(res["likely_source"], "motor")
        self.assertEqual(res["upstream_roots"], ["motor"])
        self.assertIn("bearing", res["downstream_affected"])

        res_suction = trace_causal_fault(["impeller", "suction_line", "volute_casing"], profile=profile)
        self.assertEqual(res_suction["likely_source"], "suction_line")
        anc = upstream_components("volute_casing", {"impeller": ["volute_casing"], "suction_line": ["impeller"]})
        self.assertEqual(set(anc), {"impeller", "suction_line"})


if __name__ == "__main__":
    unittest.main()
