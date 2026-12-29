"""Contract tests for the unified Monte Carlo what-if scenario engine across API and adapter."""

from __future__ import annotations

import asyncio
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api.routes_whatif import whatif as whatif_route
from app.config import Settings
from app.core.middleware import LatencyTracker
from app.schemas.whatif import WhatIfRequest, WhatIfResponse
from app.services.engine_service import EngineService, build_engine
from app.storage.db import Database
from app.storage.repository import Repository


class TestWhatIfUnified(unittest.TestCase):
    def _make_svc(self, engine_mode: str = "twinforge") -> tuple[EngineService, Database]:
        settings = Settings(engine=engine_mode, db_path=":memory:", autostart=False, seed=42)
        db = Database(":memory:")
        repo = Repository(db)
        tracker = LatencyTracker()
        adapter = build_engine(settings)
        return EngineService(settings, repo, tracker, engine=adapter), db

    def test_unified_whatif_zero_change_levers_and_sensitivity_band(self) -> None:
        svc, db = self._make_svc("twinforge")
        try:
            svc.inject("bearing_wear")
            for _ in range(30):
                svc.step()

            # 1. Zero-change preserves baseline exactly
            noop = asyncio.run(whatif_route(WhatIfRequest(), svc, asyncio.Lock()))
            WhatIfResponse(**noop)
            self.assertEqual(noop["result"], noop["baseline"])
            self.assertTrue(all(p["baseline_risk"] == p["scenario_risk"] for p in noop["trajectory"]))

            # 2. Load + ambient sensitivity band spans load_exponent {2,3,4} x ambient {0.01,0.02,0.03}
            res = asyncio.run(whatif_route(
                WhatIfRequest(
                    load_delta_pct=25,
                    ambient_delta_c=10,
                    extra_damage_pct=15,
                ),
                svc,
                asyncio.Lock(),
            ))
            WhatIfResponse(**res)
            self.assertLess(res["compute_ms"], 100.0)
            self.assertGreater(res["result"]["risk"], res["baseline"]["risk"])
            if res["baseline"]["rul_hours"] is not None and res["result"]["rul_hours"] is not None:
                self.assertLess(res["result"]["rul_hours"], res["baseline"]["rul_hours"])

            band = res["sensitivity_band"]
            self.assertIsNotNone(band)
            self.assertEqual(band["load_exponents"], [2.0, 3.0, 4.0])
            self.assertEqual(band["ambient_rates_per_degC"], [0.01, 0.02, 0.03])
            self.assertEqual(len(band["cases"]), 9)
            self.assertLessEqual(band["risk"]["min"], band["risk"]["baseline"])
            self.assertLessEqual(band["risk"]["baseline"], band["risk"]["max"])
            self.assertTrue(any("Monte Carlo" in a for a in res["assumptions"]))
            self.assertTrue(all(pt["risk_min"] <= pt["scenario_risk"] <= pt["risk_max"] for pt in res["trajectory"]))
            self.assertIsNotNone(res["optimizer_curve"])
            self.assertGreaterEqual(len(res["optimizer_curve"]["points"]), 10)

            # 3. Repair at horizon reduces risk vs unrepaired counterfactual and places chosen point on optimizer curve
            rep = asyncio.run(whatif_route(
                WhatIfRequest(
                    load_delta_pct=25,
                    ambient_delta_c=10,
                    repair_at_h=12,
                ),
                svc,
                asyncio.Lock(),
            ))
            WhatIfResponse(**rep)
            self.assertLess(rep["result"]["risk"], res["result"]["risk"])
            self.assertEqual(rep["inputs"]["repair_at_h"], 12.0)
            self.assertEqual(rep["optimizer_curve"]["chosen_repair_at_h"], 12)
            self.assertTrue(any(pt["repair_at_h"] == 12 for pt in rep["optimizer_curve"]["points"]))

            # 4. Delaying maintenance past RUL raises risk above 0.9 with critical guidance
            for _ in range(30):
                svc.step()
            delayed = asyncio.run(whatif_route(WhatIfRequest(delay_maintenance_days=30), svc, asyncio.Lock()))
            WhatIfResponse(**delayed)
            self.assertGreater(delayed["result"]["risk"], 0.9)
            self.assertIn("replacement immediately", delayed["recommendation"])
        finally:
            db.close()

    def test_fallback_engine_matches_whatif_contract(self) -> None:
        svc, db = self._make_svc("fallback")
        try:
            res = asyncio.run(whatif_route(WhatIfRequest(load_delta_pct=20, ambient_delta_c=8), svc, asyncio.Lock()))
            WhatIfResponse(**res)
            self.assertIsNotNone(res["sensitivity_band"])
            self.assertEqual(len(res["sensitivity_band"]["cases"]), 9)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
