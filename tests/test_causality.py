"""Causality tests verifying no future data influences earlier pipeline outputs."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tests.conftest import make_engine
from twinforge.simulate import generate_pump


class TestCausality(unittest.TestCase):
    def test_no_future_information_leaks_into_past_state_or_forecast(self) -> None:
        eng = make_engine()
        df, _ = generate_pump(hours=40, seed=3, fault="bearing_wear", onset_h=10, fail_h=38)
        changed = df.copy()
        changed.loc[1800:, ["vibration", "bearing_temp"]] += 25.0

        eng.reset()
        for i in range(0, 1800, 30):
            s1 = eng.ingest(df.iloc[i : i + 30].to_dict("records"))
        fc1 = eng.forecast("bearing")

        eng.reset()
        for i in range(0, 1800, 30):
            s2 = eng.ingest(changed.iloc[i : i + 30].to_dict("records"))
        fc2 = eng.forecast("bearing")

        self.assertEqual(s1, s2)
        self.assertEqual(fc1, fc2)


if __name__ == "__main__":
    unittest.main()
