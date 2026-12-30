"""Tests for closed-loop engineer approvals: mandatory reasons, modify override, scheduled repair reset, and append-only audit."""

from __future__ import annotations

import asyncio
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api.routes_approval import audit_export, latest as latest_approval, submit as submit_approval
from app.config import Settings
from app.core.errors import ValidationFailure
from app.core.middleware import LatencyTracker
from app.schemas.approval import ApprovalRequest
from app.services.approval_service import ApprovalService
from app.services.engine_service import EngineService, build_engine
from app.storage.db import Database
from app.storage.repository import Repository


class TestApprovalClosedLoop(unittest.TestCase):
    def _make_svc(self, engine_mode: str = "twinforge") -> tuple[EngineService, ApprovalService, Repository, Database]:
        settings = Settings(engine=engine_mode, db_path=":memory:", autostart=False, seed=42)
        db = Database(":memory:")
        repo = Repository(db)
        tracker = LatencyTracker()
        adapter = build_engine(settings)
        eng = EngineService(settings, repo, tracker, engine=adapter)
        return eng, ApprovalService(eng), repo, db

    def test_reject_and_modify_require_reason_and_audit_is_append_only(self) -> None:
        eng, app_svc, repo, db = self._make_svc("twinforge")
        try:
            eng.inject("bearing_wear")
            for _ in range(30):
                eng.step()

            # Reject without reason -> 422 ValidationFailure
            with self.assertRaises(ValidationFailure):
                asyncio.run(submit_approval(ApprovalRequest(decision="reject", note="   "), app_svc))

            # Modify without reason -> 422 ValidationFailure
            with self.assertRaises(ValidationFailure):
                asyncio.run(submit_approval(ApprovalRequest(decision="modify", note="", new_action="INSPECT"), app_svc))

            # Reject with valid reason logs decision without altering twin state or scheduling repair
            rej = asyncio.run(submit_approval(
                ApprovalRequest(decision="reject", reason="False spike during flush", user="eng_alice"),
                app_svc,
            ))
            self.assertEqual(rej["decision"], "reject")
            self.assertEqual(rej["user"], "eng_alice")
            self.assertIsNone(rej["work_order_id"])

            # Modify with reason & new_action updates recommended action immediately
            mod = asyncio.run(submit_approval(
                ApprovalRequest(
                    decision="modify",
                    reason="Verify bearing housing before tear-down",
                    user="eng_bob",
                    new_action="INSPECT",
                    repair_in_hours=2.0,
                ),
                app_svc,
            ))
            self.assertEqual(mod["decision"], "modify")
            self.assertEqual(mod["after_action"], "INSPECT")
            self.assertIsNotNone(mod["work_order_id"])
            rec = eng.recommendation()
            self.assertEqual(rec["action"], "INSPECT")
            self.assertIsNotNone(rec["work_order"])
            self.assertEqual(rec["work_order"]["status"], "scheduled")

            # Advance twin past scheduled 2.0h (4 ticks at 0.5h/tick) -> repair executes, component health resets, timeline logs
            before_health = mod["before_health"]
            self.assertLess(before_health, 0.90)
            after_snap = {}
            for _ in range(5):
                after_snap = eng.step()

            self.assertEqual(after_snap["status"], "normal")
            self.assertGreater(after_snap["health_score"], before_health)
            wo = repo.get_work_order(mod["work_order_id"])
            self.assertIsNotNone(wo)
            self.assertEqual(wo.status, "done")
            events = [e["message"] for e in eng.events(50)]
            self.assertTrue(any("Repair executed" in msg for msg in events))

            # Latest approval reflects post-repair after_health dynamically via repair_executions
            lat = latest_approval(app_svc)
            self.assertIsNotNone(lat["after_health"])
            self.assertGreater(lat["after_health"], lat["before_health"])

            # Append-only audit export lists BOTH prior decisions untouched (JSON + CSV)
            audit_rows = audit_export(format="json", limit=100, svc=app_svc)
            self.assertEqual(len(audit_rows), 2)
            self.assertEqual([r["decision"] for r in audit_rows], ["reject", "modify"])
            csv_resp = audit_export(format="csv", limit=100, svc=app_svc)
            self.assertIn("eng_alice", csv_resp.body.decode("utf-8"))
            self.assertIn("eng_bob", csv_resp.body.decode("utf-8"))
        finally:
            db.close()

    def test_immediate_approve_resets_component_and_records_work_order(self) -> None:
        eng, app_svc, repo, db = self._make_svc("twinforge")
        try:
            eng.inject("cavitation")
            for _ in range(35):
                st = eng.step()
            before_h = st["health_score"]
            self.assertLess(before_h, 0.90)

            res = asyncio.run(submit_approval(
                ApprovalRequest(
                    decision="approve",
                    reason="Approved immediate overhaul flush",
                    user="lead_ops",
                    repair_in_hours=0.0,
                ),
                app_svc,
            ))
            self.assertIsNotNone(res["work_order_id"])
            self.assertIsNotNone(res["after_health"])
            self.assertGreater(res["after_health"], res["before_health"])
            cur = eng.current()
            self.assertEqual(cur["status"], "normal")
            self.assertIsNotNone(cur.get("repair_event"))
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
