"""Unit tests for the shifted-physics OOD generator and public NASA IMS loader."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.ingest import load_public_dataset
from twinforge.simulate import OOD_REGIMES, generate_pump_ood


class TestOodAndPublic(unittest.TestCase):
    def test_all_ood_regimes_generate_shifted_telemetry_and_truth(self) -> None:
        for regime in OOD_REGIMES:
            df, truth = generate_pump_ood(regime, hours=24.0, seed=305, fault="bearing_wear", onset_h=8.0, fail_h=22.0)
            self.assertEqual(len(df), 24 * 60)
            self.assertEqual(len(truth), 24 * 60)
            self.assertTrue({"timestamp", "load", "ambient_temp", "vibration", "bearing_temp"}.issubset(df.columns))
            if regime == "load_ood_high":
                self.assertGreater(float(df["load"].max()), 1.45)

    def test_nasa_ims_public_loader_normalizes_without_truth_leakage(self) -> None:
        ims_path = ROOT / "data" / "raw" / "nasa_ims_bearing_set2.csv"
        df = load_public_dataset("nasa_ims", ims_path)
        self.assertGreater(len(df), 900)
        self.assertIn("vibration", df.columns)
        self.assertNotIn("damage", df.columns)
        self.assertNotIn("failed", df.columns)
        self.assertFalse(np.isnan(df["vibration"]).any())


if __name__ == "__main__":
    unittest.main()
