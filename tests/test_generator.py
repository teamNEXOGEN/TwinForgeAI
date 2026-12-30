"""Tests for synthetic telemetry generator and truth separation."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.simulate import generate, generate_pump


class TestGenerator(unittest.TestCase):
    def test_pump_generator_outputs_expected_columns_and_no_truth(self) -> None:
        df, truth = generate_pump(hours=12, seed=5, fault="bearing_wear", onset_h=3, fail_h=10)
        self.assertEqual(len(df), 720)
        self.assertEqual(len(truth), 720)
        for col in ("timestamp", "load", "ambient_temp", "vibration", "bearing_temp", "flow_rate"):
            self.assertIn(col, df.columns)
        for t_col in ("damage", "fault", "failed"):
            self.assertNotIn(t_col, df.columns)
            self.assertIn(t_col, truth.columns)
        self.assertTrue(bool(truth["failed"].iloc[-1]))

    def test_generate_defaults_to_pump_and_supports_demo(self) -> None:
        df_p, _ = generate(hours=4, seed=1)
        self.assertIn("vibration", df_p.columns)
        df_d, _ = generate(hours=4, seed=1, asset="demo", fault="comp_a", onset_h=1, fail_h=3)
        self.assertIn("a_temp", df_d.columns)


if __name__ == "__main__":
    unittest.main()
