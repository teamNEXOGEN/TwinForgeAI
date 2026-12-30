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
    build_audit_record,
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
        self.assertEqual(rej["before_action"], ACTION_SCHEDULE_REPAIR)

        mod = modify_recommendation(rec, new_action=ACTION_INSPECT, reviewer="eng_02", reason="inspect first")
        self.assertEqual(mod["status"], "modified")
        self.assertEqual(mod["action"], ACTION_INSPECT)
        self.assertEqual(mod["ai_action"], ACTION_SCHEDULE_REPAIR)
        self.assertEqual(mod["before_action"], ACTION_SCHEDULE_REPAIR)
        self.assertEqual(mod["after_action"], ACTION_INSPECT)

        with self.assertRaises(ValueError):
            apply_human_review(rec, "approve", reviewer="   ")
        with self.assertRaises(ValueError):
            reject_recommendation(rec, reviewer="eng_01", reason="   ")
        with self.assertRaises(ValueError):
            modify_recommendation(rec, new_action=ACTION_INSPECT, reviewer="eng_01", reason="")
        with self.assertRaises(ValueError):
            modify_recommendation(rec, new_action="INVALID_ACTION", reviewer="eng_01")

        aud = build_audit_record(
            decision="modify",
            user="eng_02",
            reason="inspect first",
            before_action=ACTION_SCHEDULE_REPAIR,
            after_action=ACTION_INSPECT,
            before_health=0.55,
            after_health=0.97,
            component="bearings",
            work_order_id=1,
            scheduled_for_h=4.0,
            episode=2,
        )
        self.assertEqual(aud["user"], "eng_02")
        self.assertEqual(aud["after_action"], ACTION_INSPECT)


if __name__ == "__main__":
    unittest.main()
