"""Tests for maintenance decision rules, optimizer, and pump action guidance."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.decide import (
    ACTION_CHECK_SENSORS,
    ACTION_CONTINUE_OPERATION,
    ACTION_REDUCE_LOAD_AND_REPAIR_NOW,
    ACTION_SCHEDULE_REPAIR,
    optimize_maintenance_timing,
    recommend,
)
from twinforge.profile import load_profile


class TestDecide(unittest.TestCase):
    def test_ordered_recommendation_rules(self) -> None:
        profile = load_profile()
        state = {
            "timestamp": "2027-01-02T00:00:00",
            "components": {
                "bearing": {
                    "health": 65.0,
                    "index": 0.35,
                    "anomaly_score": 5.0,
                    "alert": True,
                    "data_quality": "ok",
                }
            },
        }
        fc_sched = {
            "status": "degrading",
            "rul_h": 30.0,
            "rul_low_h": 22.0,
            "rul_high_h": 40.0,
            "risk_in_horizon": 0.4,
        }
        r1 = recommend("bearing", state, fc_sched, profile, failure_mode="bearing_wear")
        self.assertEqual(r1["action"], ACTION_SCHEDULE_REPAIR)
        self.assertEqual(r1["status"], "pending_engineer_review")
        self.assertIn("pump_guidance", r1)

        fc_now = {**fc_sched, "rul_low_h": 8.0}
        self.assertEqual(recommend("bearing", state, fc_now, profile)["action"], ACTION_REDUCE_LOAD_AND_REPAIR_NOW)

        state["components"]["bearing"]["data_quality"] = "unknown"
        self.assertEqual(recommend("bearing", state, fc_sched, profile)["action"], ACTION_CHECK_SENSORS)

        state["components"]["bearing"].update({"data_quality": "ok", "alert": False, "index": 0.0})
        no_trend = {"status": "no_trend", "rul_h": None, "rul_low_h": None, "rul_high_h": None, "risk_in_horizon": None}
        self.assertEqual(recommend("bearing", state, no_trend, profile)["action"], ACTION_CONTINUE_OPERATION)

    def test_optimizer_respects_lead_time(self) -> None:
        profile = load_profile()
        opt = optimize_maintenance_timing(0.4, 0.02, profile["maintenance"], horizon_h=48)
        self.assertEqual(opt["optimal_repair_at_h"], 12)
        self.assertGreater(opt["downtime_avoided_h"], 0.0)


if __name__ == "__main__":
    unittest.main()
