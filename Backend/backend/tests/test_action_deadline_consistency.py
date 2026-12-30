"""Grid and end-to-end consistency tests for unified action and deadline resolution."""

from __future__ import annotations

from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "Backend"))
sys.path.insert(0, str(ROOT / "Backend" / "backend"))

from app.config import Settings
from app.core.middleware import LatencyTracker
from app.services.engine_service import EngineService, build_engine
from app.storage.db import Database
from app.storage.repository import Repository
from twinforge.decide import format_deadline_hours, resolve_action_and_deadline


class TestActionDeadlineConsistency(unittest.TestCase):
    def test_grid_of_rul_risk_status_and_optimal_repair_rules(self) -> None:
        statuses = ("normal", "warning", "critical", "sensor_fault")
        ruls = (None, 0.0, 2.0, 4.0, 10.0, 24.0, 60.0)
        risks = (None, 0.05, 0.40, 0.85)
        opts = (None, 0.0, 8.0, 16.0, 48.0)
        margins = (2.0, 4.0, 6.0)

        for status in statuses:
            for rul_lo in ruls:
                for risk in risks:
                    for opt in opts:
                        for margin in margins:
                            res = resolve_action_and_deadline(
                                status,
                                rul_lo,
                                risk,
                                opt,
                                component="bearings",
                                safety_margin_h=margin,
                            )
                            act_l = res["action"].lower()
                            dl = res["deadline_hours"]

                            if status == "sensor_fault":
                                self.assertIn("inspect", act_l)
                                self.assertIsNone(dl)
                                self.assertIsNone(re.search(r"\d+\s*h", act_l))
                                continue

                            is_crit = status == "critical" or (risk is not None and risk >= 0.70)
                            is_warn = status == "warning" or (risk is not None and risk >= 0.30)

                            if not is_crit and not is_warn:
                                self.assertIn("continue", act_l)
                                self.assertIsNone(dl)
                                continue

                            if rul_lo is None:
                                self.assertIn("inspect", act_l)
                                self.assertIsNone(dl)
                                self.assertIsNone(re.search(r"\d+\s*(?:h|hour)", act_l))
                                continue

                            self.assertIsNotNone(dl)
                            bound = rul_lo - margin
                            if opt is not None:
                                bound = min(bound, opt)

                            if is_crit or bound <= 0.0:
                                self.assertEqual(dl, 0.0)
                                self.assertIn("act now", act_l)
                                if rul_lo >= margin and (opt is None or opt >= 0.0):
                                    self.assertLessEqual(dl, rul_lo - margin)
                                if opt is not None:
                                    self.assertLessEqual(dl, opt)
                            else:
                                self.assertGreater(dl, 0.0)
                                self.assertLessEqual(dl, rul_lo - margin)
                                if opt is not None:
                                    self.assertLessEqual(dl, opt)
                                self.assertIn(f"within {format_deadline_hours(dl)}", act_l)

    def _assert_bearing_wear_title_and_work_order_match(self, engine_mode: str) -> None:
        settings = Settings(engine=engine_mode, db_path=":memory:", autostart=False, seed=42)
        db = Database(":memory:")
        try:
            svc = EngineService(settings, Repository(db), LatencyTracker(), engine=build_engine(settings))
            svc.inject("bearing_wear")

            checked_inspect_no_rul = False
            checked_numeric_or_immediate = False

            for _ in range(110):
                st = svc.step()
                if st["status"] == "normal":
                    continue
                rec = svc.recommendation()
                act = rec["action"]
                dl = rec.get("act_by_hours")

                if dl is None:
                    self.assertIn("inspect", act.lower())
                    self.assertIsNone(re.search(r"\d+\s*(?:h|hour)", act.lower()))
                    wo = svc.maintenance_from_recommendation()
                    self.assertIsNone(wo.due_in_hours)
                    self.assertEqual(wo.action, act)
                    checked_inspect_no_rul = True
                elif dl <= 0.0:
                    self.assertEqual(dl, 0.0)
                    self.assertIn("act now", act.lower())
                    wo = svc.maintenance_from_recommendation()
                    self.assertEqual(wo.due_in_hours, 0.0)
                    self.assertEqual(wo.action, act)
                    checked_numeric_or_immediate = True
                    break
                else:
                    token = format_deadline_hours(dl)
                    self.assertIn(f"within {token}", act)
                    rul_lo = st["rul_hours"].get("p10")
                    if rul_lo is not None:
                        self.assertLessEqual(dl, rul_lo - settings.costs.safety_margin_h + 1e-6)
                    if rec.get("optimal_repair_at_h") is not None:
                        self.assertLessEqual(dl, float(rec["optimal_repair_at_h"]) + 1e-6)
                    wo = svc.maintenance_from_recommendation()
                    self.assertEqual(wo.due_in_hours, dl)
                    self.assertEqual(wo.action, act)
                    checked_numeric_or_immediate = True

                # What-if counterfactual uses identical resolver and never emits fixed "within 72"
                wi = svc.whatif({"load_delta_pct": 15.0})
                self.assertNotIn("within 72", wi["recommendation"])
                self.assertIn("act_by_hours", wi)
                self.assertNotIn("within 72", act)

            self.assertTrue(checked_inspect_no_rul or checked_numeric_or_immediate)
        finally:
            db.close()

    def test_bearing_wear_twinforge_and_fallback_consistency(self) -> None:
        self._assert_bearing_wear_title_and_work_order_match("twinforge")
        self._assert_bearing_wear_title_and_work_order_match("fallback")


if __name__ == "__main__":
    unittest.main()
