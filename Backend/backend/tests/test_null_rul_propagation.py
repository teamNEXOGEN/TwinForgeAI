"""Verify healthy/no-trend states return null RUL + reason code across engines, optimizer, whatif, and schemas."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings
from app.core.middleware import LatencyTracker
from app.schemas.forecast import Forecast
from app.schemas.metrics import RulVsTruth
from app.schemas.state import TwinState
from app.schemas.whatif import WhatIfResponse
from app.services.engine_service import EngineService, build_engine
from app.services.simulated_engine import SimulatedEngine
from app.storage.db import Database
from app.storage.repository import Repository


class TestNullRulPropagation(unittest.TestCase):
    def _make_svc(self, engine_mode: str = "twinforge") -> tuple[EngineService, Database]:
        settings = Settings(engine=engine_mode, db_path=":memory:", autostart=False, seed=42)
        db = Database(":memory:")
        repo = Repository(db)
        tracker = LatencyTracker()
        adapter = build_engine(settings)
        return EngineService(settings, repo, tracker, engine=adapter), db

    def test_twinforge_healthy_and_early_wear_return_null_rul_with_reason(self) -> None:
        svc, db = self._make_svc("twinforge")
        try:
            st = svc.current()
            TwinState(**st)
            self.assertEqual(st["rul_hours"], {"p10": None, "p50": None, "p90": None})
            self.assertIsNone(st["rul_p25_h"])
            self.assertEqual(st["rul_reason"], "healthy")

            # Early bearing wear right after inject (t = 0.5h < onset 4.0h) has no degrading trend yet
            early = svc.inject("bearing_wear")
            TwinState(**early)
            self.assertEqual(early["rul_hours"], {"p10": None, "p50": None, "p90": None})
            self.assertIn(early["rul_reason"], ("healthy", "no_trend"))

            # What-if & recommendation & forecast & rul-vs-truth must all handle null RUL without crashing
            rec = svc.recommendation()
            self.assertIn("action", rec)

            fc = svc.forecast(10)
            Forecast(**fc)
            self.assertEqual(fc["rul_hours"], {"p10": None, "p50": None, "p90": None})
            self.assertIn(fc["rul_reason"], ("healthy", "no_trend"))

            wi_noop = svc.whatif({})
            WhatIfResponse(**wi_noop)
            self.assertEqual(wi_noop["baseline"], wi_noop["result"])
            self.assertIsNone(wi_noop["baseline"]["rul_hours"])
            self.assertIsNone(wi_noop["result"]["rul_hours"])

            wi_load = svc.whatif({"load_delta_pct": 25, "ambient_delta_c": 8})
            WhatIfResponse(**wi_load)
            self.assertIsNone(wi_load["result"]["rul_hours"])
            self.assertGreaterEqual(wi_load["result"]["risk"], wi_load["baseline"]["risk"])

            rvt = svc.rul_vs_truth(50)
            RulVsTruth(**rvt)
            self.assertIsNone(rvt["summary"]["mae_h"])

            # Early degradation at long horizon may report lower-bound ('beyond_training_range');
            # advancing inside the training horizon yields numeric CQR quantiles ('degrading').
            for _ in range(30):
                deg = svc.step()
            TwinState(**deg)
            self.assertIn(deg["rul_reason"], ("beyond_training_range", "degrading"))
            for _ in range(8):
                deg = svc.step()
            TwinState(**deg)
            self.assertEqual(deg["rul_reason"], "degrading")
            self.assertIsNotNone(deg["rul_hours"]["p50"])
            self.assertLessEqual(deg["rul_hours"]["p10"], deg["rul_hours"]["p50"])
            self.assertLessEqual(deg["rul_hours"]["p50"], deg["rul_hours"]["p90"])
        finally:
            db.close()

    def test_fallback_engine_also_returns_null_rul_without_nominal_life_product(self) -> None:
        svc, db = self._make_svc("fallback")
        try:
            self.assertIsInstance(svc.engine, SimulatedEngine)
            st = svc.current()
            TwinState(**st)
            self.assertEqual(st["rul_hours"], {"p10": None, "p50": None, "p90": None})
            self.assertIn(st["rul_reason"], ("healthy", "no_trend"))

            wi = svc.whatif({"load_delta_pct": 20, "repair_at_h": 12})
            WhatIfResponse(**wi)
            self.assertIsNone(wi["baseline"]["rul_hours"])
            self.assertIsNone(wi["result"]["rul_hours"])
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
