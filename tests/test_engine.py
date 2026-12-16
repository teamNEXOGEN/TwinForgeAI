"""Tests for Engine pipeline lifecycle, reset, ingest, forecast, advise, and what_if."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tests.conftest import make_engine
from twinforge.simulate import generate_pump


class TestEngine(unittest.TestCase):
    def test_engine_lifecycle_and_timestamp_validation(self) -> None:
        eng = make_engine()
        df, _ = generate_pump(hours=3, seed=9)
        snap = eng.ingest(df.to_dict("records"))
        self.assertEqual(snap["asset_id"], "centrifugal_pump_01")
        self.assertEqual(eng.forecast("bearing")["status"], "no_trend")
        self.assertEqual(eng.advise("bearing")["action"], "CONTINUE_OPERATION")

        with self.assertRaises(ValueError):
            eng.ingest(df.iloc[:10].to_dict("records"))

        eng.reset()
        self.assertEqual(len(eng.buffer), 0)
        with self.assertRaises(KeyError):
            eng.forecast("bearing")


if __name__ == "__main__":
    unittest.main()
