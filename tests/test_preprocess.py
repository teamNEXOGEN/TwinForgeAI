"""Tests for causal alignment, validation flags, and quality aggregation."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.preprocess import align, component_quality_status, validate
from twinforge.profile import load_profile
from twinforge.simulate import generate_pump


class TestPreprocess(unittest.TestCase):
    def test_align_looks_backward_only(self) -> None:
        a = pd.DataFrame(
            {"timestamp": pd.to_datetime(["2027-01-01 00:00", "2027-01-01 00:02"]), "x": [1, 2]}
        )
        b = pd.DataFrame({"timestamp": pd.to_datetime(["2027-01-01 00:01:30"]), "y": [9]})
        out = align([a, b])
        self.assertTrue(np.isnan(out.loc[1, "y"]))
        self.assertEqual(out.loc[2, "y"], 9)

    def test_stuck_missing_and_out_of_range_are_flagged_and_blanked(self) -> None:
        profile = load_profile()
        df, _ = generate_pump(hours=2, seed=5)
        df.loc[40:60, "vibration"] = 2.5
        df.loc[70, "bearing_temp"] = 999.0
        df.loc[80, "motor_temp"] = np.nan

        clean, flags = validate(df, profile)
        self.assertEqual(flags.loc[55, "vibration"], "stuck")
        self.assertEqual(flags.loc[70, "bearing_temp"], "out_of_range")
        self.assertEqual(flags.loc[80, "motor_temp"], "missing")
        self.assertTrue(np.isnan(clean.loc[55, "vibration"]))
        self.assertTrue(np.isnan(clean.loc[70, "bearing_temp"]))

    def test_component_quality_status_levels(self) -> None:
        self.assertEqual(
            component_quality_status(
                {"vibration": "ok", "bearing_temp": "ok", "load": "ok", "ambient_temp": "ok"},
                ["vibration", "bearing_temp"],
                ["load", "ambient_temp"],
            ),
            "ok",
        )
        self.assertEqual(
            component_quality_status(
                {"vibration": "ok", "bearing_temp": "missing", "load": "ok", "ambient_temp": "ok"},
                ["vibration", "bearing_temp"],
                ["load", "ambient_temp"],
            ),
            "reduced",
        )
        self.assertEqual(
            component_quality_status(
                {"vibration": "missing", "bearing_temp": "stuck", "load": "ok", "ambient_temp": "ok"},
                ["vibration", "bearing_temp"],
                ["load", "ambient_temp"],
            ),
            "unknown",
        )


if __name__ == "__main__":
    unittest.main()
