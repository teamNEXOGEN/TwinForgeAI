"""Tests for data-driven AI/ML scenarios, inject parameters, metadata, 422 validation, and 130-tick stability."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import create_app
from app.config import Settings
from app.services.scenario_catalog import load_scenario_catalog


async def _run_asgi(app, method: str, path: str, body: dict | None = None) -> tuple[int, dict | list]:
    raw = json.dumps(body).encode("utf-8") if body is not None else b""
    headers = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(raw)).encode()),
        (b"authorization", b"Bearer twinforge-operator-dev"),
        (b"x-session-id", b"scenario_test_session"),
    ]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    sent_body = False

    async def receive():
        nonlocal sent_body
        if not sent_body:
            sent_body = True
            return {"type": "http.request", "body": raw, "more_body": False}
        return {"type": "http.disconnect"}

    messages: list[dict] = []

    async def send(msg: dict):
        messages.append(msg)

    await app(scope, receive, send)
    start = next(m for m in messages if m["type"] == "http.response.start")
    payload = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    return start["status"], json.loads(payload.decode("utf-8"))


async def _with_app(fn):
    settings = Settings(engine="twinforge", db_path=":memory:", autostart=False, seed=42, log_level="WARNING")
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        return await fn(app)


class TestDataDrivenScenarios(unittest.TestCase):
    def test_scenario_catalog_matches_yaml_configs(self) -> None:
        catalog = load_scenario_catalog()
        expected = {
            "normal_operation",
            "high_load_normal",
            "bearing_wear",
            "cavitation",
            "overheating",
            "seal_leakage",
            "suction_blockage",
            "shaft_misalignment",
            "coupling_looseness",
            "volute_erosion",
            "wear_ring_clearance",
            "sudden_fault",
            "multi_fault",
            "sensor_stuck",
            "sensor_dropout",
            "sensor_drift",
            "extreme_weather",
            "historical_failure_replay",
        }
        self.assertEqual(set(catalog.keys()), expected)

    def test_api_inject_validation_metadata_and_params(self) -> None:
        async def scenario(app):
            status, listed = await _run_asgi(app, "GET", "/api/scenarios")
            self.assertEqual(status, 200)
            self.assertEqual(len(listed), 18)
            for name in ("multi_fault", "extreme_weather", "historical_failure_replay", "volute_erosion"):
                self.assertIn(name, listed)

            status, meta_list = await _run_asgi(app, "GET", "/api/scenarios/metadata")
            self.assertEqual(status, 200)
            self.assertEqual(len(meta_list), 18)
            by_name = {m["name"]: m for m in meta_list}
            self.assertEqual(by_name["bearing_wear"]["fault_type"], "bearing_wear")
            self.assertEqual(by_name["bearing_wear"]["expected_component"], "bearing")
            self.assertEqual(by_name["bearing_wear"]["expected_lead_time_h"], 24.0)
            self.assertEqual(by_name["historical_failure_replay"]["expected_lead_time_h"], 12.0)

            # Unknown scenario returns 422 with list of valid names
            status, bad = await _run_asgi(app, "POST", "/api/scenarios/inject", {"scenario": "unknown_meltdown"})
            self.assertEqual(status, 422)
            self.assertEqual(bad["code"], "validation_error")
            self.assertIn("multi_fault", bad["error"])
            self.assertEqual(set(bad["detail"]["valid_scenarios"]), set(listed))

            # Parameter validation returns 422
            for bad_payload in (
                {"scenario": "bearing_wear", "severity": -0.1},
                {"scenario": "bearing_wear", "severity": 1.2},
                {"scenario": "bearing_wear", "onset_offset_h": 200.0},
                {"scenario": "bearing_wear", "seed": -5},
                {},
            ):
                st, _ = await _run_asgi(app, "POST", "/api/scenarios/inject", bad_payload)
                self.assertEqual(st, 422, bad_payload)

            # Valid inject returns parameters and metadata
            status, data = await _run_asgi(
                app,
                "POST",
                "/api/scenarios/inject",
                {"scenario": "multi_fault", "severity": 0.75, "onset_offset_h": 2.0, "seed": 77},
            )
            self.assertEqual(status, 200)
            self.assertEqual(data["scenario"], "multi_fault")
            self.assertEqual(data["severity"], 0.75)
            self.assertEqual(data["onset_offset_h"], 2.0)
            self.assertEqual(data["seed"], 77)
            self.assertEqual(data["fault_type"], "multi_fault")
            self.assertEqual(data["expected_component"], "bearing")
            self.assertEqual(data["expected_components"], ["bearing", "motor"])
            self.assertEqual(data["expected_lead_time_h"], 20.0)

        asyncio.run(_with_app(scenario))

    def test_severity_and_onset_offset_and_seed_reproducibility(self) -> None:
        async def scenario(app):
            st1, _ = await _run_asgi(app, "POST", "/api/scenarios/inject", {"scenario": "bearing_wear", "severity": 1.0, "seed": 101})
            self.assertEqual(st1, 200)
            await _run_asgi(app, "POST", "/api/replay/step", {"speed": 45})
            _, v2_full = await _run_asgi(app, "GET", "/api/v2/state")
            bearing_full = next(c for c in v2_full["components"] if c["id"] == "bearing")

            st2, _ = await _run_asgi(app, "POST", "/api/scenarios/inject", {"scenario": "bearing_wear", "severity": 0.5, "seed": 101})
            self.assertEqual(st2, 200)
            await _run_asgi(app, "POST", "/api/replay/step", {"speed": 45})
            _, v2_half = await _run_asgi(app, "GET", "/api/v2/state")
            bearing_half = next(c for c in v2_half["components"] if c["id"] == "bearing")

            self.assertLess(bearing_half["index"], bearing_full["index"])
            self.assertGreater(bearing_half["health"], bearing_full["health"])

            # Onset offset +12h delays onset compared to 0h
            await _run_asgi(app, "POST", "/api/scenarios/inject", {"scenario": "bearing_wear", "severity": 1.0, "onset_offset_h": 12.0, "seed": 101})
            await _run_asgi(app, "POST", "/api/replay/step", {"speed": 20})  # 10h elapsed < 16h onset
            _, v2_delayed = await _run_asgi(app, "GET", "/api/v2/state")
            bearing_delayed = next(c for c in v2_delayed["components"] if c["id"] == "bearing")
            self.assertFalse(bearing_delayed["alert"])

        asyncio.run(_with_app(scenario))

    def test_all_18_config_scenarios_run_130_ticks_without_error(self) -> None:
        async def scenario(app):
            _, names = await _run_asgi(app, "GET", "/api/scenarios")
            self.assertEqual(len(names), 18)
            for name in names:
                st, _ = await _run_asgi(app, "POST", "/api/scenarios/inject", {"scenario": name, "seed": 42})
                self.assertEqual(st, 200, f"inject failed for {name}")
                st_step, _ = await _run_asgi(app, "POST", "/api/replay/step", {"speed": 130})
                self.assertEqual(st_step, 200, f"130 ticks failed for {name}")
                st_v2, v2 = await _run_asgi(app, "GET", "/api/v2/state")
                self.assertEqual(st_v2, 200)
                self.assertEqual(v2["scenario"], name)
                self.assertEqual(len(v2["components"]), 9)
                self.assertEqual(len(v2["signals"]), 9)

            # extreme_weather avoids false asset alarms over 130 ticks
            await _run_asgi(app, "POST", "/api/scenarios/inject", {"scenario": "extreme_weather", "seed": 404})
            await _run_asgi(app, "POST", "/api/replay/step", {"speed": 60})
            _, ew_v2 = await _run_asgi(app, "GET", "/api/v2/state")
            self.assertEqual(ew_v2["status"], "normal")

        asyncio.run(_with_app(scenario))


if __name__ == "__main__":
    unittest.main()
