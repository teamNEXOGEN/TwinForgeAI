"""Contract tests for /api/v2/state, WebSocket v2 stream, OpenAPI schemas, and v1 parity."""

from __future__ import annotations

import asyncio
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import WebSocketDisconnect

from app.api.routes_state import get_state, get_state_v2
from app.api.ws_state import ws_state, ws_state_v2
from app.config import Settings
from app.core.middleware import LatencyTracker
from app.main import create_app
from app.schemas.state import TwinState
from app.schemas.state_v2 import TwinStateV2
from app.services.broadcast import ConnectionManager
from app.services.engine_service import EngineService, build_engine
from app.services.replay_service import ReplayService
from app.services.twinforge_adapter import TwinForgeAdapter
from app.storage.db import Database
from app.storage.repository import Repository


class _FakeWebSocket:
    def __init__(self, incoming: list[str] | None = None, app_state: SimpleNamespace | None = None) -> None:
        self.accepted = False
        self.sent: list[dict] = []
        self._incoming = list(incoming or [])
        self.app = SimpleNamespace(state=app_state) if app_state is not None else SimpleNamespace(state=SimpleNamespace())

    async def accept(self) -> None:
        self.accepted = True

    async def send_json(self, data: dict) -> None:
        self.sent.append(data)

    async def send_text(self, text: str) -> None:
        self.sent.append(json.loads(text))

    async def receive_text(self) -> str:
        if self._incoming:
            return self._incoming.pop(0)
        raise WebSocketDisconnect(1000)


class TestStateV2Contract(unittest.TestCase):
    def _make_svc(self) -> tuple[EngineService, TwinForgeAdapter, Database]:
        settings = Settings(engine="twinforge", db_path=":memory:", autostart=False, seed=42)
        db = Database(":memory:")
        repo = Repository(db)
        tracker = LatencyTracker()
        adapter = build_engine(settings)
        assert isinstance(adapter, TwinForgeAdapter)
        svc = EngineService(settings, repo, tracker, engine=adapter)
        return svc, adapter, db

    def test_v2_matches_raw_engine_output_counts_and_values(self) -> None:
        svc, adapter, db = self._make_svc()
        try:
            profile = adapter.aiml.profile
            expected_comp_ids = list(profile["components"].keys())
            expected_sig_ids = list(adapter.aiml.baseline.signals)
            self.assertEqual(len(expected_comp_ids), 9)
            self.assertEqual(len(expected_sig_ids), 9)

            # 1. Healthy baseline state -> v2 == raw engine output
            v2_healthy = get_state_v2(svc)
            TwinStateV2(**v2_healthy)
            TwinState(**get_state(svc))

            self.assertEqual([c["id"] for c in v2_healthy["components"]], expected_comp_ids)
            self.assertEqual([s["id"] for s in v2_healthy["signals"]], expected_sig_ids)
            self.assertIsNone(v2_healthy["diagnosis"])

            raw_snap = adapter.aiml.state.snapshot()
            raw_z = adapter.aiml.latest_signed_z
            for c_v2 in v2_healthy["components"]:
                c_raw = raw_snap["components"][c_v2["id"]]
                self.assertEqual(c_v2["health"], c_raw["health"])
                self.assertEqual(c_v2["index"], c_raw["index"])
                self.assertEqual(c_v2["z"], c_raw["anomaly_score"])
                self.assertEqual(c_v2["alert"], c_raw["alert"])
                self.assertEqual(c_v2["data_quality"], c_raw["data_quality"])
                self.assertIsNone(c_v2["rul"]["p50"])
                self.assertEqual(c_v2["rul"]["reason"], "healthy")

            for s_v2 in v2_healthy["signals"]:
                s_raw = raw_snap["signals"][s_v2["id"]]
                self.assertEqual(s_v2["measured"], s_raw["value"])
                self.assertEqual(s_v2["expected"], s_raw["expected"])
                self.assertEqual(s_v2["quality"], s_raw["quality"])
                self.assertAlmostEqual(s_v2["z"], float(raw_z[s_v2["id"]]), places=6)

            # 2. Asset fault (bearing_wear) -> top3 candidates, causal path, calibrated risk_24h, v1 parity
            svc.inject("bearing_wear")
            for _ in range(30):
                svc.step()

            v2_fault = get_state_v2(svc)
            v1_fault = get_state(svc)
            TwinStateV2(**v2_fault)
            TwinState(**v1_fault)

            raw_dx = adapter.aiml.latest_diagnosis
            raw_fc_bearing = adapter.aiml.forecast("bearing")
            raw_snap_fault = adapter.aiml.state.snapshot()
            bearing_v2 = next(c for c in v2_fault["components"] if c["id"] == "bearing")

            self.assertEqual(bearing_v2["health"], raw_snap_fault["components"]["bearing"]["health"])
            self.assertEqual(bearing_v2["index"], raw_snap_fault["components"]["bearing"]["index"])
            self.assertEqual(bearing_v2["rul"]["p10"], raw_fc_bearing["rul_low_h"])
            self.assertEqual(bearing_v2["rul"]["p50"], raw_fc_bearing["rul_h"])
            self.assertEqual(bearing_v2["rul"]["p90"], raw_fc_bearing["rul_high_h"])
            self.assertEqual(bearing_v2["rul"]["reason"], raw_fc_bearing["reason"])

            dx_v2 = v2_fault["diagnosis"]
            self.assertIsNotNone(dx_v2)
            self.assertEqual(dx_v2["verdict"], "asset")
            self.assertGreaterEqual(len(dx_v2["top3"]), 1)
            self.assertLessEqual(len(dx_v2["top3"]), 3)
            self.assertEqual(dx_v2["top3"][0]["mode"], raw_dx["failure_candidates"][0]["failure_mode"])
            self.assertTrue(len(dx_v2["causal_path"]) >= 1)

            self.assertTrue(v2_fault["risk_24h"]["calibrated"])
            self.assertEqual(v2_fault["risk_24h"]["p"], round(float(raw_fc_bearing["risk_in_horizon"]), 4))
            self.assertIsNone(v2_fault["risk_24h"]["lo"])
            self.assertIsNone(v2_fault["risk_24h"]["hi"])

            # v1 keeps 5 components and 6 core telemetry sensors derived from v2
            self.assertEqual(len(v1_fault["components"]), 5)
            self.assertEqual(v1_fault["twin_time"], v2_fault["twin_time"])
            self.assertEqual(v1_fault["diagnosis"]["component"], "bearings")

            # 3. Sensor drift -> verdict == 'sensor', top3 == [] (never synthesized)
            svc.inject("sensor_drift")
            for _ in range(12):
                svc.step()
            v2_sensor = get_state_v2(svc)
            TwinStateV2(**v2_sensor)
            self.assertIsNotNone(v2_sensor["diagnosis"])
            self.assertEqual(v2_sensor["diagnosis"]["verdict"], "sensor")
            self.assertEqual(v2_sensor["diagnosis"]["top3"], [])
            for s in v2_sensor["signals"]:
                if s["z"] is not None:
                    self.assertFalse(math.isnan(s["z"]))
        finally:
            db.close()

    def test_openapi_publishes_all_v2_models_with_examples(self) -> None:
        app = create_app(Settings(engine="twinforge", db_path=":memory:", autostart=False, seed=42))
        schema = app.openapi()
        self.assertIn("/api/v2/state", schema["paths"])
        schemas = schema["components"]["schemas"]
        for name in (
            "TwinStateV2",
            "ComponentStateV2",
            "SignalStateV2",
            "RulV2",
            "DiagnosisV2",
            "DiagnosisCandidateV2",
            "Risk24hV2",
            "TwinTimeV2",
        ):
            self.assertIn(name, schemas, f"Missing {name} in OpenAPI schema")
            self.assertIn("example", schemas[name], f"Missing example on {name} OpenAPI schema")

    def test_websocket_v2_stream_and_versioned_broadcast(self) -> None:
        svc, _, db = self._make_svc()
        manager = ConnectionManager()
        app_state = SimpleNamespace(engine=svc, manager=manager)
        settings = svc.settings
        replay = ReplayService(svc, manager, settings)

        async def _run() -> None:
            ws_v2 = _FakeWebSocket(incoming=["ping"], app_state=app_state)
            await ws_state_v2(ws_v2)
            self.assertTrue(ws_v2.accepted)
            self.assertEqual(ws_v2.sent[0]["type"], "state_v2")
            self.assertEqual(len(ws_v2.sent[0]["data"]["components"]), 9)
            self.assertEqual(len(ws_v2.sent[0]["data"]["signals"]), 9)
            self.assertEqual(ws_v2.sent[1], {"type": "pong"})

            # Also verify /ws/state with ?version=1 vs "v2" command
            ws_v1 = _FakeWebSocket(incoming=["v2"], app_state=app_state)
            await ws_state(ws_v1, version="1")
            self.assertEqual(ws_v1.sent[0]["type"], "state")
            self.assertEqual(len(ws_v1.sent[0]["data"]["components"]), 5)
            self.assertEqual(ws_v1.sent[1]["type"], "state_v2")
            self.assertEqual(len(ws_v1.sent[1]["data"]["components"]), 9)

            # Live broadcast delivers state to v1 clients and state_v2 to v2 clients concurrently
            c1 = _FakeWebSocket(app_state=app_state)
            c2 = _FakeWebSocket(app_state=app_state)
            await manager.connect(c1, version="1")
            await manager.connect(c2, version="2")
            await replay.step(1)
            self.assertEqual(c1.sent[-1]["type"], "state")
            self.assertEqual(len(c1.sent[-1]["data"]["components"]), 5)
            self.assertEqual(c2.sent[-1]["type"], "state_v2")
            self.assertEqual(len(c2.sent[-1]["data"]["components"]), 9)

        try:
            asyncio.run(_run())
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
