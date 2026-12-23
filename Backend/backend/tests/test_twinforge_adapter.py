"""Tests verifying TwinForgeAdapter (real AI/ML Engine + Agents) & Backend latency metrics."""

from __future__ import annotations

import asyncio
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api.routes_admin import agents as agents_endpoint, stats
from app.api.routes_components import failure_modes as failure_modes_endpoint
from app.api.routes_evaluation import (
    benchmarks as benchmarks_endpoint,
    historical_replay as historical_replay_endpoint,
    run_stress_tests as run_stress_tests_endpoint,
    training_report as training_report_endpoint,
)
from app.api.routes_maintenance import maintenance_history as maintenance_history_endpoint
from app.api.routes_metrics import metrics as metrics_endpoint
from app.api.routes_recommendation import recommendation as recommendation_endpoint
from app.api.routes_scenarios import list_scenarios as scenarios_endpoint
from app.config import Settings
from app.core.middleware import LatencyTracker
from app.services.agent_service import AgentService
from app.services.engine_service import EngineService, build_engine
from app.services.replay_service import ReplayService
from app.services.scenario_service import ScenarioService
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
        self.assertIn("motor_temp_c", cur["telemetry"])
        self.assertIn("seal_leakage_ml_min", cur["telemetry"])
        self.assertIn("motor_temp_c", cur.get("expected_extra", {}))
        self.assertTrue(bool(cur.get("recommendation_hash")))
        self.assertIn("event_count", cur)
        self.assertEqual(cur.get("engine_mode"), "twinforge")
        self.assertFalse(cur.get("is_fallback"))
        self.assertTrue(cur.get("forecaster_loaded"))
        self.assertIn("baseline", cur.get("model_versions", {}))
        self.assertIn("forecaster", cur.get("model_versions", {}))
        self.assertTrue(bool(cur.get("twin_clock")))
        self.assertEqual(len(cur["components"]), 5)

        # Fallback transition is visible within 1 tick when forecaster drops or engine switches
        saved_fc = adapter.aiml.rul_forecaster
        adapter.aiml.rul_forecaster = None
        fb_snap = svc.step()
        self.assertEqual(fb_snap["engine_mode"], "fallback")
        self.assertTrue(fb_snap["is_fallback"])
        self.assertFalse(fb_snap["forecaster_loaded"])
        adapter.aiml.rul_forecaster = saved_fc
        recov_snap = svc.step()
        self.assertEqual(recov_snap["engine_mode"], "twinforge")
        self.assertFalse(recov_snap["is_fallback"])
        self.assertTrue(recov_snap["forecaster_loaded"])

        # Runtime engine switch API method reflects fallback/simulated/twinforge immediately
        fb_via_switch = svc.switch_engine("fallback")
        self.assertEqual(fb_via_switch["engine_mode"], "fallback")
        self.assertTrue(fb_via_switch["is_fallback"])
        sim_via_switch = svc.switch_engine("simulated")
        self.assertEqual(sim_via_switch["engine_mode"], "simulated")
        self.assertTrue(sim_via_switch["is_fallback"])
        restored = svc.switch_engine("twinforge")
        self.assertEqual(restored["engine_mode"], "twinforge")
        self.assertFalse(restored["is_fallback"])
        self.assertTrue(restored["forecaster_loaded"])

        # Core vs extended scenarios and failure modes
        self.assertEqual(len(svc.scenarios(include_extended=False)), 9)
        self.assertEqual(len(svc.scenarios(include_extended=True)), 14)
        self.assertEqual(len(failure_modes_endpoint(include_extended=False, engine=svc)), 4)
        self.assertEqual(len(failure_modes_endpoint(include_extended=True, engine=svc)), 9)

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
        self.assertIn("bearings", snap["diagnosis"].get("causal_chain", []))

        # What-if supports load, heat, delay, component degradation, sensor fault, repair_at_h, and extrapolating
        wi = svc.whatif({
            "load_delta_pct": 50,
            "ambient_delta_c": 10,
            "delay_maintenance_days": 5,
            "component": "bearings",
            "extra_damage_pct": 25,
            "sensor_fault": "stuck",
            "repair_at_h": 24,
        })
        self.assertIn("downtime_avoided_h", wi)
        self.assertIn("net_savings_usd", wi)
        self.assertEqual(len(wi["trajectory"]), 15)
        self.assertTrue(wi["extrapolating"])
        self.assertGreaterEqual(len(wi["assumptions"]), 1)

        # Recommendation invokes AI/ML timing optimizer
        rec = recommendation_endpoint(svc)
        self.assertIsNotNone(rec.get("optimal_repair_at_h"))
        self.assertIsNotNone(rec.get("expected_cost_usd"))
        self.assertIsNotNone(rec.get("downtime_avoided_h"))

        # Extended AI/ML fault scenario injection works end-to-end
        svc.inject("volute_erosion")
        for _ in range(10):
            ex_snap = svc.step()
        self.assertEqual(ex_snap["scenario"], "volute_erosion")

        # Metrics endpoint includes live api_p95_ms and cycle_p95_ms
        m = metrics_endpoint(svc)
        self.assertIsNotNone(m["api_p95_ms"])
        self.assertIsNotNone(m["cycle_p95_ms"])

        # Admin stats and /api/agents report active 4-agent orchestrator
        st = stats(svc, repo)
        self.assertTrue(st["agents_available"])
        self.assertIsNotNone(st["last_agent_run"])
        ag = agents_endpoint(svc)
        self.assertTrue(ag["available"])
        self.assertEqual(len(ag["agents"]), 4)

        # Evaluation benchmarks, historical failure replay, and maintenance history endpoints
        bm = benchmarks_endpoint()
        self.assertIn("a1_monitoring", bm)
        self.assertIn("a2_prediction", bm)
        hr = historical_replay_endpoint()
        self.assertTrue(hr.get("available"))
        tr = training_report_endpoint()
        self.assertTrue(tr.get("available"))
        self.assertIn("suction_pressure_note", tr)
        st_res = run_stress_tests_endpoint()
        self.assertTrue(st_res.get("available"), st_res)
        self.assertEqual(st_res.get("passed"), 7)
        mh = maintenance_history_endpoint()
        self.assertGreaterEqual(len(mh), 1)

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
