"""API & service tests for asset calibration endpoints, auth guard, refusal (422), and envelope flags."""

from __future__ import annotations

import asyncio
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api.routes_admin import CalibrateRequest, calibrate_asset, get_calibration, health as health_endpoint
from app.api.routes_state import get_state, get_state_v2
from app.api.routes_telemetry import ingest as ingest_endpoint
from app.config import Settings
from app.core.errors import UnauthorizedError, ValidationFailure
from app.dependencies import require_operator
from app.main import create_app
from app.schemas.state import TwinState
from app.schemas.state_v2 import TwinStateV2
from app.schemas.telemetry import TelemetryReading


class TestCalibrationAPI(unittest.TestCase):
    def test_calibration_workflow_auth_and_state_flags(self) -> None:
        async def _scenario() -> None:
            settings = Settings(
                engine="twinforge",
                db_path=":memory:",
                autostart=False,
                seed=42,
                allow_degraded=False,
                operator_token="op-secret",
                judge_token="judge-secret",
            )
            app = create_app(settings)
            async with app.router.lifespan_context(app):
                sess = await app.state.sessions.get_or_create("cal-api-test-1")
                engine = sess.engine
                replay = sess.replay
                lock = sess.lock
                repo = app.state.repo
                manager = app.state.manager

                # 1. Verify /api/calibrate requires operator bearer token (401 on missing auth)
                fake_unauth_req = SimpleNamespace(app=app, headers={})
                with self.assertRaises(UnauthorizedError):
                    require_operator(fake_unauth_req)
                fake_auth_req = SimpleNamespace(app=app, headers={"Authorization": "Bearer op-secret"})
                self.assertEqual(require_operator(fake_auth_req), "operator")

                cal0 = get_calibration(engine=engine)
                self.assertFalse(cal0["calibrated"])
                h0 = health_endpoint(settings=settings, engine=engine, repo=repo, manager=manager)
                self.assertFalse(h0["calibrated"])

                # 2. Step 6 ticks -> 180 healthy 60s samples with load variation
                for _ in range(6):
                    engine.step()

                cal_res = await calibrate_asset(
                    body=CalibrateRequest(min_samples=120, min_load_span=0.01),
                    engine=engine,
                    replay=replay,
                    lock=lock,
                    _role="operator",
                )
                self.assertTrue(cal_res["calibrated"])
                self.assertGreaterEqual(cal_res["sample_count"], 120)
                self.assertEqual(len(cal_res["load_range"]), 2)
                self.assertEqual(len(cal_res["ambient_range"]), 2)

                h1 = health_endpoint(settings=settings, engine=engine, repo=repo, manager=manager)
                self.assertTrue(h1["calibrated"])

                s1 = TwinState(**get_state(engine=engine)).model_dump()
                self.assertTrue(s1["calibrated"])
                self.assertFalse(s1["outside_calibrated_envelope"])

                s2 = TwinStateV2(**get_state_v2(engine=engine)).model_dump()
                self.assertTrue(s2["calibrated"])
                self.assertFalse(s2["outside_calibrated_envelope"])

                # 3. Push live telemetry outside calibrated load & ambient bounds -> outside_calibrated_envelope
                tel = dict(s1["telemetry"])
                tel["load_pct"] = 119.0
                tel["ambient_temp_c"] = 54.0
                s_out = await ingest_endpoint(
                    reading=TelemetryReading(**tel),
                    engine=engine,
                    lock=lock,
                )
                self.assertTrue(s_out["outside_calibrated_envelope"])
                self.assertGreaterEqual(len(s_out["envelope_warnings"]), 1)

        asyncio.run(_scenario())

    def test_refuses_calibration_when_fault_present_in_window(self) -> None:
        async def _scenario() -> None:
            settings = Settings(
                engine="twinforge",
                db_path=":memory:",
                autostart=False,
                seed=77,
                allow_degraded=False,
                operator_token="op-secret",
            )
            app = create_app(settings)
            async with app.router.lifespan_context(app):
                sess = await app.state.sessions.get_or_create("cal-api-refuse-1")
                engine = sess.engine
                replay = sess.replay
                lock = sess.lock

                engine.inject("bearing_wear", severity=1.0, onset_offset_h=0.0, seed=77)
                for _ in range(18):
                    engine.step()

                with self.assertRaises(ValidationFailure) as ctx:
                    await calibrate_asset(
                        body=CalibrateRequest(min_samples=120, min_load_span=0.01),
                        engine=engine,
                        replay=replay,
                        lock=lock,
                        _role="operator",
                    )
                self.assertEqual(ctx.exception.status_code, 422)
                self.assertIn("refus", str(ctx.exception.message).lower())

        asyncio.run(_scenario())


if __name__ == "__main__":
    unittest.main()
