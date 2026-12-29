"""Contract tests for /api/evaluation/benchmark, /api/evaluation/live, and WS push timing."""

from __future__ import annotations

import asyncio
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api.routes_evaluation import benchmark, live_evaluation
from app.config import Settings
from app.core.middleware import LatencyTracker
from app.services.broadcast import ConnectionManager
from app.services.engine_service import EngineService, build_engine
from app.services.replay_service import ReplayService
from app.storage.db import Database
from app.storage.repository import Repository


class TestEvaluationEvidence(unittest.TestCase):
    def _make_services(self) -> tuple[EngineService, ReplayService, Database]:
        settings = Settings(engine="twinforge", db_path=":memory:", autostart=False, seed=42)
        db = Database(":memory:")
        repo = Repository(db)
        tracker = LatencyTracker()
        adapter = build_engine(settings)
        svc = EngineService(settings, repo, tracker, engine=adapter)
        mgr = ConnectionManager()
        replay = ReplayService(svc, mgr, settings)
        return svc, replay, db

    def test_benchmark_endpoint_serves_results_json_and_stress_badges(self) -> None:
        bm = benchmark()
        self.assertTrue(bm["files_loaded"]["metrics_a1_monitoring.json"])
        self.assertTrue(bm["files_loaded"]["metrics_a2_prediction.json"])
        self.assertTrue(bm["files_loaded"]["metrics_a3_whatif.json"])
        self.assertTrue(bm["files_loaded"]["metrics_diagnosis_calibration.json"])
        self.assertTrue(bm["files_loaded"]["live_metrics.json"])
        self.assertTrue(bm["files_loaded"]["metrics_ood.json"])
        self.assertTrue(bm["files_loaded"]["metrics_public_bearing.json"])
        self.assertTrue(bm["files_loaded"]["metrics_state_estimation.json"])
        self.assertTrue(bm["files_loaded"]["metrics_whatif_consistency.json"])
        self.assertTrue(bm["files_loaded"]["metrics_policy_50plus.json"])
        self.assertIn("bearing_wear", bm["a1_monitoring"])
        self.assertIn("policy_comparison", bm["a3_whatif"])
        self.assertIn("per_signal", bm["state_estimation"])
        self.assertIn("disclosure", bm["whatif_consistency"])
        self.assertGreaterEqual(len(bm["whatif_consistency"]["cases"]), 5)
        self.assertGreaterEqual(bm["policy_50plus"]["n_episodes"], 50)
        self.assertIn("avg_cost_ci95", bm["policy_50plus"]["policies"]["predictive"])
        self.assertIn("per_regime", bm["ood_evaluation"])
        self.assertIn("noise_x15", bm["ood_evaluation"]["per_regime"])
        self.assertTrue(bm["public_bearing"]["available"])
        self.assertIn("limitations", bm["public_bearing"])
        self.assertEqual(len(bm["diagnosis_calibration"]["reliability_bins"]), 5)
        self.assertEqual(bm["stress_tests"]["passed"], 7)

    def test_live_evaluation_per_episode_confusion_reliability_and_ws_latency(self) -> None:
        svc, replay, db = self._make_services()
        try:
            async def _run() -> None:
                svc.inject("bearing_wear")
                await replay.step(30)

            asyncio.run(_run())
            live = live_evaluation(svc)
            self.assertGreater(live["overall"]["samples"], 0)
            self.assertGreaterEqual(len(live["per_episode"]), 1)
            cm = live["confusion_matrix"]
            self.assertEqual(cm["total"], cm["tp"] + cm["fp"] + cm["fn"] + cm["tn"])
            self.assertEqual(len(live["reliability_bins"]), 5)

            ws_lat = live["latency"]["ingest_to_ws_ms"]
            self.assertGreaterEqual(ws_lat["count"], 1)
            self.assertIsNotNone(ws_lat["p50_ms"])
            self.assertIsNotNone(ws_lat["p95_ms"])
            self.assertGreaterEqual(len(ws_lat["histogram"]), 5)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
