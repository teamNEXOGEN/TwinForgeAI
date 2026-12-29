"""Reproducibility tests verifying identical seed and config give identical outputs."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tests.conftest import make_engine
from twinforge.simulate import generate_pump


class TestReproducibility(unittest.TestCase):
    def test_same_seed_gives_identical_data_and_twin_snapshot(self) -> None:
        df1, t1 = generate_pump(hours=24, seed=77, fault="bearing_wear", onset_h=8, fail_h=22)
        df2, t2 = generate_pump(hours=24, seed=77, fault="bearing_wear", onset_h=8, fail_h=22)
        self.assertTrue(df1.equals(df2))
        self.assertTrue(t1.equals(t2))

        eng1 = make_engine(seed=100)
        eng2 = make_engine(seed=100)
        for i in range(0, len(df1), 30):
            s1 = eng1.ingest(df1.iloc[i : i + 30].to_dict("records"))
            s2 = eng2.ingest(df2.iloc[i : i + 30].to_dict("records"))
        self.assertEqual(s1, s2)
        self.assertEqual(eng1.forecast("bearing"), eng2.forecast("bearing"))


if __name__ == "__main__":
    unittest.main()
