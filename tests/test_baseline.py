"""Tests for Ridge state-estimation baseline and residual persistence."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.profile import load_profile
from twinforge.simulate import generate_pump
from twinforge.state import Baseline


class TestBaseline(unittest.TestCase):
    def test_fit_expected_residuals_and_save_load(self) -> None:
        profile = load_profile()
        train, _ = generate_pump(
            hours=24, seed=1, load_mean=0.80, load_amp=0.45, ambient_mean=28.0, ambient_amp=12.0
        )
        val, _ = generate_pump(
            hours=12, seed=101, load_mean=0.80, load_amp=0.45, ambient_mean=28.0, ambient_amp=12.0
        )
        base = Baseline().fit(train, profile, validation_healthy=val)
        resid = base.residuals(val)
        self.assertLess(resid["vibration"].abs().mean(), 0.2)
        self.assertLess(resid["bearing_temp"].abs().mean(), 1.0)
        self.assertGreater(base.sigma["vibration"], 0.0)

        with tempfile.TemporaryDirectory() as tmp:
            base.save(tmp)
            loaded = Baseline.load(tmp)
            self.assertTrue(loaded.expected(val.iloc[:10]).equals(base.expected(val.iloc[:10])))


if __name__ == "__main__":
    unittest.main()
