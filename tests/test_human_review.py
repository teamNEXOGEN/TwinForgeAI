"""Tests for human-in-the-loop review: approve, reject, modify."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.decide import (
    ACTION_INSPECT,
    ACTION_SCHEDULE_REPAIR,
    apply_human_review,
    approve_recommendation,
    modify_recommendation,
    reject_recommendation,
)


class TestHumanReview(unittest.TestCase):
    def test_approve_reject_modify_and_validation(self) -> None:
        rec = {
            "component": "bearing",
            "action": ACTION_SCHEDULE_REPAIR,
            "reasons": ["health 70/100"],
            "status": "pending_engineer_review",
        }
        app = approve_recommendation(rec, reviewer="eng_01", notes="ok")
        self.assertEqual(app["status"], "approved")
        self.assertEqual(app["ai_action"], ACTION_SCHEDULE_REPAIR)

        rej = reject_recommendation(rec, reviewer="eng_01", reason="defer")
        self.assertEqual(rej["status"], "rejected")

        mod = modify_recommendation(rec, new_action=ACTION_INSPECT, reviewer="eng_02", reason="inspect first")
        self.assertEqual(mod["status"], "modified")
        self.assertEqual(mod["action"], ACTION_INSPECT)
        self.assertEqual(mod["ai_action"], ACTION_SCHEDULE_REPAIR)

        with self.assertRaises(ValueError):
            apply_human_review(rec, "approve", reviewer="   ")
        with self.assertRaises(ValueError):
            modify_recommendation(rec, new_action="INVALID_ACTION", reviewer="eng_01")


if __name__ == "__main__":
    unittest.main()
