"""Leakage-prevention tests verifying ground truth never reaches pipeline modules."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tests.conftest import make_engine
from twinforge.ingest import assert_not_truth_path, load_telemetry_csv, strip_truth_columns
from twinforge.simulate import generate_pump


class TestNoLeakage(unittest.TestCase):
    def test_truth_paths_and_columns_blocked_from_ingestion(self) -> None:
        with self.assertRaises(ValueError):
            assert_not_truth_path("data/truth/truth_bearing_wear.csv")
        with self.assertRaises(ValueError):
            load_telemetry_csv(ROOT / "data" / "truth" / "truth_bearing_wear.csv")

        df, truth = generate_pump(hours=2, seed=1, fault="bearing_wear", onset_h=0.5, fail_h=1.8)
        merged = pd.concat([df, truth[["damage", "fault", "failed"]]], axis=1)
        stripped = strip_truth_columns(merged)
        for col in ("damage", "fault", "failed"):
            self.assertNotIn(col, stripped.columns)

    def test_pipeline_src_never_reads_data_truth(self) -> None:
        pipeline_dirs = ("ingest", "preprocess", "state", "anomaly", "predict", "twin", "whatif", "decide", "agents")
        for sub in pipeline_dirs:
            for py_file in (ROOT / "src" / "twinforge" / sub).glob("*.py"):
                text = py_file.read_text(encoding="utf-8")
                if sub == "ingest" and py_file.name == "schema.py":
                    continue
                self.assertNotIn("data/truth", text, f"Found truth path reference in {py_file}")


if __name__ == "__main__":
    unittest.main()
