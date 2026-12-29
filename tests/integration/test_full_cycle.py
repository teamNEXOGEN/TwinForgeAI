"""Integration tests covering the full TwinForgeAI cycle from ingest to recommendation."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge import Engine
from twinforge.decide import apply_human_review
from twinforge.evaluate import detection
from twinforge.ingest import strip_truth_columns
from twinforge.preprocess import align
from twinforge.simulate import generate_pump


def _feed_engine(engine: Engine, df: pd.DataFrame, chunk: int = 30) -> dict:
    engine.reset()
    snap: dict = {}
    for i in range(0, len(df), chunk):
        snap = engine.ingest(df.iloc[i : i + chunk].to_dict("records"))
    return snap


class TestFullCycle(unittest.TestCase):
    """End-to-end integration tests for the centrifugal water pump pipeline."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = Engine()

    def test_ingest_through_recommendation_and_review_cycle(self) -> None:
        self.assertEqual(self.engine.profile["asset_id"], "centrifugal_pump_01")

        # 1. Healthy baseline operation stays quiet
        df_healthy, _ = generate_pump(hours=6, seed=11, fault=None)
        snap_h = _feed_engine(self.engine, df_healthy)
        self.assertFalse(any(c["alert"] for c in snap_h["components"].values()))
        self.assertEqual(self.engine.advise("bearing")["action"], "CONTINUE_OPERATION")

        # 2. Bearing wear progression -> alert -> diagnosis -> forecast -> what-if -> decision -> review
        df_fault, truth = generate_pump(
            hours=48, seed=202, fault="bearing_wear", onset_h=12, fail_h=60
        )
        self.engine.reset()
        alerts_seq: list[bool] = []
        snap_f: dict = {}
        for i in range(0, len(df_fault), 30):
            part = df_fault.iloc[i : i + 30]
            snap_f = self.engine.ingest(part.to_dict("records"))
            alerts_seq.extend([snap_f["components"]["bearing"]["alert"]] * len(part))

        self.assertTrue(snap_f["components"]["bearing"]["alert"])
        diag = self.engine.diagnose()
        self.assertEqual(diag["likely_source"], "bearing")
        self.assertEqual(diag["likely_failure_mode"], "bearing_wear")

        fc = self.engine.forecast("bearing")
        self.assertEqual(fc["status"], "degrading")
        self.assertLessEqual(fc["rul_low_h"], fc["rul_h"])
        self.assertLessEqual(fc["rul_h"], fc["rul_high_h"])
        self.assertGreaterEqual(fc["risk_in_horizon"], 0.0)
        self.assertLessEqual(fc["risk_in_horizon"], 1.0)

        before = self.engine.state.snapshot()
        wi = self.engine.what_if("bearing", load_factor=1.3)
        self.assertEqual(self.engine.state.snapshot(), before)
        self.assertGreaterEqual(
            wi["modified"]["index_path"][-1], wi["baseline"]["index_path"][-1]
        )
        self.assertTrue(len(wi["modified"]["assumptions"]) >= 2)

        rec = self.engine.advise("bearing")
        self.assertNotEqual(rec["action"], "CONTINUE_OPERATION")
        self.assertEqual(rec["status"], "pending_engineer_review")
        self.assertEqual(rec["failure_mode"], "bearing_wear")
        self.assertIn("pump_guidance", rec)

        reviewed = apply_human_review(rec, decision="approve", reviewer="eng_lead")
        self.assertEqual(reviewed["status"], "approved")
        self.assertEqual(reviewed["ai_action"], rec["action"])

        # 3. Post-hoc evaluation against separated ground truth
        det = detection(alerts_seq, truth["damage"] > 0.05)
        det_onset = detection(alerts_seq, truth["damage"] > 0.0)
        self.assertGreater(det["precision"], 0.9)
        self.assertGreater(det["recall"], 0.5)
        # Early detection of real damage between onset (12h) and damage=0.05 is valid;
        # pre-onset false alarms must remain strictly zero.
        self.assertEqual(det_onset["false_alarms_per_day"], 0.0)
        self.assertGreaterEqual(len(self.engine.store.events()), 1)

    def test_multi_stream_align_and_sqlite_persistence(self) -> None:
        df, _ = generate_pump(hours=3, seed=22)
        stream_a = df[["timestamp", "load", "ambient_temp", "vibration", "bearing_temp"]]
        stream_b = df[
            [
                "timestamp",
                "motor_temp",
                "suction_pressure",
                "discharge_pressure",
                "flow_rate",
                "rpm",
                "motor_current",
                "seal_leakage",
            ]
        ].iloc[::2]

        aligned = align([stream_a, stream_b], freq="60s", tolerance="90s")
        self.assertEqual(len(aligned), len(df))

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "cycle.db"
            eng = Engine(db=str(db_path))
            snap = _feed_engine(eng, strip_truth_columns(aligned))
            self.assertEqual(snap["asset_id"], "centrifugal_pump_01")
            self.assertGreaterEqual(len(eng.store.history()), 1)

    def test_sensor_loss_to_check_sensors_cycle(self) -> None:
        df, _ = generate_pump(hours=4, seed=33)
        df.loc[150:, ["vibration", "bearing_temp"]] = np.nan
        snap = _feed_engine(self.engine, df)
        self.assertEqual(snap["components"]["bearing"]["data_quality"], "unknown")
        self.assertFalse(snap["components"]["bearing"]["alert"])
        self.assertEqual(self.engine.advise("bearing")["action"], "CHECK_SENSORS")

    def test_future_maintenance_ignored_and_old_timestamp_rejected(self) -> None:
        df, _ = generate_pump(hours=2, seed=44)
        _feed_engine(self.engine, df)

        self.engine.history = [
            {"ts": "2027-05-01T00:00:00", "component": "bearing", "work": "bearing swap"}
        ]
        rec = self.engine.advise("bearing")
        self.assertIn("no maintenance record for this component", rec["reasons"])
        self.engine.history = []

        with self.assertRaises(ValueError):
            self.engine.ingest(df.iloc[:10].to_dict("records"))


if __name__ == "__main__":
    unittest.main()
