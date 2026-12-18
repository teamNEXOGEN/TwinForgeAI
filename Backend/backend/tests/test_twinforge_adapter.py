"""Tests verifying TwinForgeAdapter (real AI/ML Engine + Agents) & Backend latency metrics."""

from __future__ import annotations

import asyncio
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api.routes_admin import stats
from app.api.routes_metrics import metrics as metrics_endpoint
from app.config import Settings
from app.core.middleware import LatencyTracker
from app.services.agent_service import AgentService
from app.services.engine_service import EngineService, build_engine
from app.services.twinforge_adapter import TwinForgeAdapter
from app.storage.db import Database
from app.storage.repository import Repository


class TestTwinForgeBackendIntegration(unittest.TestCase):
    def test_agent_service_loads_orchestrator(self) -> None:
        svc = AgentService()
        self.assertTrue(svc.available)
        self.assertIsNotNone(svc.orchestrator)
        self.assertEqual(len(svc.orchestrator.agents), 4)

    def test_twinforge_adapter_lifecycle_whatif_and_latency(self) -> None:
        settings = Settings(engine="twinforge", db_path=":memory:", autostart=False, seed=42)
        db = Database(":memory:")
        repo = Repository(db)
        tracker = LatencyTracker()
        tracker.add(12.5)
        tracker.add(18.0)

        adapter = build_engine(settings)
        self.assertIsInstance(adapter, TwinForgeAdapter)
        svc = EngineService(settings, repo, tracker, engine=adapter)

        cur = svc.current()
        self.assertEqual(cur["scenario"], "normal_operation")
        self.assertEqual(cur["status"], "normal")
        self.assertIn("vibration_mm_s", cur["telemetry"])
        self.assertEqual(len(cur["components"]), 5)

        # High load normal must stay healthy (A1)
        svc.inject("high_load_normal")
        for _ in range(12):
            snap = svc.step()
        self.assertEqual(snap["status"], "normal")

        # Fault injection triggers warning/alert and agent orchestration
        svc.inject("bearing_wear")
        for _ in range(30):
            snap = svc.step()
        self.assertIn(snap["status"], ("warning", "critical"))
        self.assertIsNotNone(snap["diagnosis"])
        self.assertEqual(snap["diagnosis"]["component"], "bearings")

        # What-if uses acceleration law cleanly
        wi = svc.whatif({"load_delta_pct": 30, "ambient_delta_c": 10, "delay_maintenance_days": 5})
        self.assertGreaterEqual(wi["result"]["risk"], wi["baseline"]["risk"])
        self.assertEqual(len(wi["trajectory"]), 15)

        # Metrics endpoint includes live api_p95_ms and cycle_p95_ms
        m = metrics_endpoint(svc)
        self.assertIsNotNone(m["api_p95_ms"])
        self.assertIsNotNone(m["cycle_p95_ms"])

        # Admin stats reports active agents
        st = stats(svc, repo)
        self.assertTrue(st["agents_available"])
        self.assertIsNotNone(st["last_agent_run"])

        # External ingest remains truth-free
        ing = svc.ingest({
            "vibration_mm_s": 1.9,
            "bearing_temp_c": 47.0,
            "motor_current_a": 19.0,
            "discharge_pressure_bar": 5.4,
            "suction_pressure_bar": 1.7,
            "flow_m3h": 95.0,
            "load_pct": 75.0,
            "ambient_temp_c": 28.0,
            "speed_rpm": 2900.0,
        })
        self.assertEqual(ing["scenario"], "external_feed")
        db.close()


if __name__ == "__main__":
    unittest.main()
