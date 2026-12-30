"""Tests for sensor disruption robustness (missing, stuck, out-of-range)."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tests.conftest import make_engine
from twinforge.evaluate import evaluate_disruption_run, robustness_score
from twinforge.preprocess import validate
from twinforge.simulate import generate_pump, inject_sensor_disruption


class TestRobustness(unittest.TestCase):
    def test_missing_stuck_and_out_of_range_never_crash_or_show_healthy(self) -> None:
        eng = make_engine()
        df, _ = generate_pump(hours=6, seed=4)
        dis_df, inj_mask = inject_sensor_disruption(df, kind="dropout", signal="bearing_temp", start_idx=200)
        dis_df.loc[inj_mask, "vibration"] = np.nan

        dq_labels: list[str] = []
        alerts_h: list[bool] = []
        for i in range(0, len(dis_df), 30):
            part = dis_df.iloc[i : i + 30]
            snap = eng.ingest(part.to_dict("records"))
            dq_labels.extend([snap["components"]["bearing"]["data_quality"]] * len(part))
            alerts_h.extend([snap["components"]["bearing"]["alert"]] * len(part))

        _, flags = validate(dis_df, eng.profile)
        run_eval = evaluate_disruption_run(
            crashed=False,
            injected_mask=inj_mask,
            flagged_mask=(flags["bearing_temp"] != "ok").to_numpy(),
            alerts_on_healthy=alerts_h,
            data_quality_labels=dq_labels,
            sensor_dead_mask=inj_mask,
        )
        self.assertTrue(run_eval["passed"])
        self.assertTrue(run_eval["never_shows_healthy_when_dead"])
        self.assertEqual(robustness_score([run_eval])["score"], 1.0)


if __name__ == "__main__":
    unittest.main()
