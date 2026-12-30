"""Tests for end-to-end historical failure replay API, computed threshold delta, and zero truth leakage."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings
from app.main import create_app


async def _run_asgi(app, method: str, path: str) -> tuple[int, dict | list]:
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": [(b"content-type", b"application/json")],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    messages: list[dict] = []

    async def send(msg: dict):
        messages.append(msg)

    await app(scope, receive, send)
    start = next(m for m in messages if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    return start["status"], json.loads(body.decode("utf-8")) if body else {}


class TestHistoricalReplayApi(unittest.TestCase):
    def test_list_and_run_historical_replay_without_leaking_truth(self) -> None:
        settings = Settings(engine="twinforge", db_path=":memory:", autostart=False)
        app = create_app(settings)

        async def _check() -> None:
            async with app.router.lifespan_context(app):
                st, catalog = await _run_asgi(app, "GET", "/api/replay/historical")
                self.assertEqual(st, 200)
                ids = {item["id"] for item in catalog}
                self.assertIn("historical_failure_replay", ids)
                self.assertIn("cavitation", ids)

                # Guard that predictor Engine.ingest never receives truth columns
                from twinforge import Engine

                seen_columns: set[str] = set()
                orig_ingest = Engine.ingest

                def _spy_ingest(self_eng, records):
                    for rec in records:
                        seen_columns.update(rec.keys())
                    return orig_ingest(self_eng, records)

                with patch.object(Engine, "ingest", _spy_ingest):
                    st2, payload = await _run_asgi(app, "GET", "/api/replay/historical/historical_failure_replay")

                self.assertEqual(st2, 200)
                self.assertTrue(payload["available"])
                self.assertTrue(seen_columns)
                for forbidden in ("damage", "failed", "fault", "truth", "true_rul"):
                    self.assertNotIn(forbidden, seen_columns)

                # Verify computed markers & callout
                self.assertIsNotNone(payload["earliest_warning_timestamp"])
                self.assertIsNotNone(payload["threshold_alarm_timestamp"])
                self.assertGreater(payload["earlier_than_threshold_h"], 0.0)
                self.assertIn("earlier than the threshold alarm", payload["warned_earlier_callout"])

                pts = payload["points"]
                self.assertGreater(len(pts), 50)
                self.assertEqual(sum(1 for p in pts if p["earliest_warning"]), 1)
                self.assertEqual(sum(1 for p in pts if p["first_threshold_alarm"]), 1)
                self.assertEqual(sum(1 for p in pts if p["failure_point"]), 1)
                self.assertIsNotNone(pts[-1]["truth_damage"])
                self.assertIsNotNone(pts[-1]["truth_rul_hours"])

                # Unknown historical failure ID -> 422
                st_bad, _ = await _run_asgi(app, "GET", "/api/replay/historical/not_a_real_episode")
                self.assertEqual(st_bad, 422)

        asyncio.run(_check())


if __name__ == "__main__":
    unittest.main()
