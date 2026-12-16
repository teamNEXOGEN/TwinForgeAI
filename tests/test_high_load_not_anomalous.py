"""Test proving heavy load alone raises no anomaly alert on a healthy pump."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tests.conftest import make_engine
from twinforge.simulate import run_scenario


class TestHighLoadNotAnomalous(unittest.TestCase):
    def test_heavy_load_healthy_raises_no_alert(self) -> None:
        eng = make_engine()
        df, _ = run_scenario("high_load_normal", hours=24, seed=11)
        for i in range(0, len(df), 30):
            snap = eng.ingest(df.iloc[i : i + 30].to_dict("records"))
            self.assertFalse(any(c["alert"] for c in snap["components"].values()))


if __name__ == "__main__":
    unittest.main()
