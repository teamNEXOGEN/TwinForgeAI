"""Tests for multi-session twins, RBAC Bearer tokens, LAN CORS, non-blocking to_thread execution, and WAL batch persistence."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from statistics import quantiles
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from starlette.websockets import WebSocketDisconnect

from app.api.ws_state import ws_state
from app.config import Settings, load_settings
from app.main import create_app


async def _run_asgi(
    app,
    method: str,
    path: str,
    body: dict | None = None,
    *,
    headers: dict[str, str] | None = None,
    query: str = "",
) -> tuple[int, dict | list, dict[str, str]]:
    raw = json.dumps(body).encode("utf-8") if body is not None else b""
    req_headers: list[tuple[bytes, bytes]] = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(raw)).encode()),
    ]
    for k, v in (headers or {}).items():
        req_headers.append((k.lower().encode("ascii"), v.encode("ascii")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": query.encode("ascii"),
        "headers": req_headers,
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
    resp_headers = {
        k.decode("latin1").lower(): v.decode("latin1")
        for k, v in start.get("headers", [])
    }
    payload = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    if not payload:
        decoded: dict | list = {}
    else:
        try:
            decoded = json.loads(payload.decode("utf-8"))
        except Exception:
            decoded = {"raw": payload.decode("utf-8", errors="replace")}
    return start["status"], decoded, resp_headers


class _SessionFakeWS:
    def __init__(self, app, session_id: str, incoming: list[str] | None = None) -> None:
        self.app = app
        self.query_params = {"session_id": session_id}
        self.cookies = {}
        self.accepted = False
        self.sent: list[dict] = []
        self._incoming = list(incoming or [])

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


class TestSessionsAuthWal(unittest.TestCase):
    def test_env_tokens_and_lan_cors_expansion(self) -> None:
        env = {
            "TWINFORGE_VIEWER_TOKEN": "v-tok-1",
            "TWINFORGE_OPERATOR_TOKEN": "op-tok-2",
            "TWINFORGE_JUDGE_TOKEN": "jdg-tok-3",
            "TWINFORGE_CORS_ORIGINS": "http://localhost:5173",
            "TWINFORGE_LAN_HOST": "192.168.1.77",
        }
        s = load_settings(env=env)
        self.assertEqual(s.viewer_token, "v-tok-1")
        self.assertEqual(s.operator_token, "op-tok-2")
        self.assertEqual(s.judge_token, "jdg-tok-3")
        self.assertIn("http://localhost:5173", s.cors_origins)
        self.assertIn("http://192.168.1.77:5173", s.cors_origins)

    def test_rbac_auth_viewer_operator_judge(self) -> None:
        settings = Settings(
            engine="twinforge",
            db_path=":memory:",
            autostart=False,
            viewer_token="v-secret",
            operator_token="op-secret",
            judge_token="jdg-secret",
            cors_origins=["http://192.168.1.77:5173"],
        )
        app = create_app(settings)

        async def _check() -> None:
            async with app.router.lifespan_context(app):
                # 1. Viewer watches without a token
                st, body, hdrs = await _run_asgi(app, "GET", "/api/state")
                self.assertEqual(st, 200)
                self.assertIn("x-session-id", hdrs)
                self.assertIn("twinforge_session=", hdrs.get("set-cookie", ""))

                # 2. CORS allows configured LAN host and blocks disallowed origin
                st_opt, _, cors_ok = await _run_asgi(
                    app,
                    "OPTIONS",
                    "/api/state",
                    headers={
                        "Origin": "http://192.168.1.77:5173",
                        "Access-Control-Request-Method": "GET",
                    },
                )
                self.assertEqual(st_opt, 200)
                self.assertEqual(cors_ok.get("access-control-allow-origin"), "http://192.168.1.77:5173")

                # 3. Unauthenticated POST to inject / reset / approve / admin -> 401
                for m, p, b in (
                    ("POST", "/api/scenarios/inject", {"scenario": "bearing_wear"}),
                    ("POST", "/api/replay/reset", None),
                    ("POST", "/api/approval", {"decision": "approve", "note": "ok"}),
                    ("GET", "/api/admin/stats", None),
                    ("POST", "/api/admin/engine", {"mode": "fallback"}),
                ):
                    code, _, _ = await _run_asgi(app, m, p, b)
                    self.assertEqual(code, 401, f"{m} {p} expected 401 unauthenticated")

                # 4. Viewer bearer token gets 403 on operator/judge endpoints
                for m, p, b in (
                    ("POST", "/api/scenarios/inject", {"scenario": "bearing_wear"}),
                    ("POST", "/api/replay/reset", None),
                    ("POST", "/api/approval", {"decision": "approve", "note": "ok"}),
                    ("GET", "/api/admin/stats", None),
                ):
                    code, _, _ = await _run_asgi(
                        app, m, p, b, headers={"Authorization": "Bearer v-secret"}
                    )
                    self.assertEqual(code, 403, f"{m} {p} expected 403 for viewer")

                # 5. Operator allowed on inject/approve/reset, forbidden (403) on admin
                c_inj, _, _ = await _run_asgi(
                    app,
                    "POST",
                    "/api/scenarios/inject",
                    {"scenario": "bearing_wear"},
                    headers={"Authorization": "Bearer op-secret", "X-Session-Id": "op_sess"},
                )
                self.assertEqual(c_inj, 200)
                c_adm, _, _ = await _run_asgi(
                    app,
                    "GET",
                    "/api/admin/stats",
                    headers={"Authorization": "Bearer op-secret"},
                )
                self.assertEqual(c_adm, 403)

                # 6. Judge allowed on admin
                c_jdg, stats_body, _ = await _run_asgi(
                    app,
                    "GET",
                    "/api/admin/stats",
                    headers={"Authorization": "Bearer jdg-secret"},
                )
                self.assertEqual(c_jdg, 200)
                self.assertIn("active_sessions", stats_body)
                self.assertIn("db_wal_queue", stats_body)

        asyncio.run(_check())

    def test_two_browsers_isolated_sessions_and_idle_reaper(self) -> None:
        settings = Settings(
            engine="twinforge",
            db_path=":memory:",
            autostart=False,
            operator_token="op-tok",
            session_idle_timeout_s=5.0,
        )
        app = create_app(settings)

        async def _check() -> None:
            async with app.router.lifespan_context(app):
                op_hdr_a = {"Authorization": "Bearer op-tok"}
                op_hdr_b = {"Authorization": "Bearer op-tok"}

                # Browser A injects bearing_wear via cookie
                _, _, h_a = await _run_asgi(app, "GET", "/api/state", query="session_id=browser_a")
                self.assertEqual(h_a["x-session-id"], "browser_a")
                st_a, _, _ = await _run_asgi(
                    app,
                    "POST",
                    "/api/scenarios/inject",
                    {"scenario": "bearing_wear"},
                    headers={**op_hdr_a, "Cookie": "twinforge_session=browser_a"},
                )
                self.assertEqual(st_a, 200)

                # Browser B stays healthy (normal_operation) or injects cavitation independently
                st_b, _, _ = await _run_asgi(
                    app,
                    "POST",
                    "/api/scenarios/inject",
                    {"scenario": "cavitation"},
                    headers={**op_hdr_b, "Cookie": "twinforge_session=browser_b"},
                )
                self.assertEqual(st_b, 200)

                _, s_a, _ = await _run_asgi(app, "GET", "/api/state", headers={"Cookie": "twinforge_session=browser_a"})
                _, s_b, _ = await _run_asgi(app, "GET", "/api/state", headers={"Cookie": "twinforge_session=browser_b"})
                self.assertEqual(s_a["scenario"], "bearing_wear")
                self.assertEqual(s_b["scenario"], "cavitation")

                # Session-scoped WS rooms isolate broadcasts
                ws_a = _SessionFakeWS(app, "browser_a", incoming=["ping"])
                await ws_state(ws_a, version="1")
                self.assertEqual(ws_a.sent[0]["data"]["scenario"], "bearing_wear")
                self.assertEqual(ws_a.sent[1], {"type": "pong"})

                ws_b = _SessionFakeWS(app, "browser_b", incoming=["ping"])
                await ws_state(ws_b, version="1")
                self.assertEqual(ws_b.sent[0]["data"]["scenario"], "cavitation")

                # Idle reaper removes expired browser sessions once idle > configured timeout
                app.state.sessions.settings.session_idle_timeout_s = 0.05
                await asyncio.sleep(0.1)
                reaped = await app.state.sessions.reap_expired()
                self.assertGreaterEqual(reaped, 2)

        asyncio.run(_check())

    def test_nonblocking_step_latency_and_batched_wal_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_file = Path(tmp) / "wal_test.db"
            settings = Settings(
                engine="twinforge",
                db_path=str(db_file),
                autostart=True,
                tick_seconds=0.1,
                db_batch_size=8,
                db_flush_interval_s=0.05,
                operator_token="op-tok",
            )
            app = create_app(settings)

            async def _check() -> None:
                async with app.router.lifespan_context(app):
                    await _run_asgi(
                        app,
                        "POST",
                        "/api/scenarios/inject",
                        {"scenario": "bearing_wear"},
                        headers={"Authorization": "Bearer op-tok"},
                        query="session_id=lat_sess",
                    )

                    # Concurrent HTTP GET /api/state while replay loop is ticking in background threads
                    latencies_ms: list[float] = []
                    for _ in range(30):
                        t0 = time.perf_counter()
                        code, _, _ = await _run_asgi(app, "GET", "/api/state", query="session_id=lat_sess")
                        self.assertEqual(code, 200)
                        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                        await asyncio.sleep(0.015)

                    p95_ms = quantiles(latencies_ms, n=100, method="inclusive")[94]
                    self.assertLess(p95_ms, 100.0, f"HTTP p95 latency {p95_ms:.2f} ms exceeded 100 ms")

                    # Force queued batch flush and verify WAL batched commits persisted states cleanly
                    app.state.repo.db.flush()
                    st_count = app.state.repo.count_states()
                    wal_stats = app.state.repo.db.stats()
                    self.assertGreaterEqual(st_count, 1)
                    self.assertGreaterEqual(wal_stats["committed_ops"], 1)

            asyncio.run(_check())

    def test_default_session_ticks_do_not_leak_into_isolated_ws_session(self) -> None:
        settings = Settings(
            engine="twinforge",
            db_path=":memory:",
            autostart=True,
            tick_seconds=0.05,
            operator_token="op-tok",
        )
        app = create_app(settings)

        async def _check() -> None:
            async with app.router.lifespan_context(app):
                ws_iso = _SessionFakeWS(app, "browser_iso")
                await app.state.sessions.get_or_create("browser_iso")
                await app.state.manager.connect(ws_iso, version="2", session_id="browser_iso")

                st, _, _ = await _run_asgi(
                    app,
                    "POST",
                    "/api/scenarios/inject",
                    {"scenario": "cavitation"},
                    headers={"Authorization": "Bearer op-tok", "X-Session-Id": "browser_iso"},
                )
                self.assertEqual(st, 200)

                # Ignore any pre-inject startup ticks from browser_iso itself; verify no subsequent
                # default-session normal_operation ticks leak into browser_iso's WebSocket stream.
                ws_iso.sent.clear()
                await asyncio.sleep(0.35)
                scenarios_seen = [
                    msg["data"]["scenario"]
                    for msg in ws_iso.sent
                    if msg.get("type") == "state_v2"
                ]
                self.assertGreaterEqual(len(scenarios_seen), 1)
                self.assertEqual(set(scenarios_seen), {"cavitation"})

        asyncio.run(_check())


if __name__ == "__main__":
    unittest.main()
