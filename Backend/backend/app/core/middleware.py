"""Request timing middleware: feeds the latency numbers shown on the Evaluation page."""
from __future__ import annotations

import re
import time
from collections import deque
from statistics import quantiles
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

SESSION_COOKIE_NAME = "twinforge_session"
_SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def sanitize_session_id(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip()
    return cleaned if _SESSION_RE.match(cleaned) else None


def resolve_session_id(request: Request) -> tuple[str, bool]:
    """Extract session_id from query/header/cookie, or mint a new ID for anonymous sessions."""
    q_sid = sanitize_session_id(request.query_params.get("session_id"))
    if q_sid:
        return q_sid, False
    h_sid = sanitize_session_id(request.headers.get("X-Session-Id"))
    if h_sid:
        return h_sid, False
    c_sid = sanitize_session_id(request.cookies.get(SESSION_COOKIE_NAME))
    if c_sid:
        return c_sid, False
    return uuid.uuid4().hex[:16], True


class LatencyTracker:
    """Keeps the last N request/pipeline durations (ms) and reports percentiles & histograms."""

    DEFAULT_EDGES_MS: tuple[float, ...] = (0.0, 5.0, 15.0, 30.0, 60.0, 120.0, 250.0, 500.0)

    def __init__(self, size: int = 2000):
        self._ms: deque[float] = deque(maxlen=size)

    def add(self, ms: float) -> None:
        self._ms.append(float(ms))

    def summary(self) -> dict:
        n = len(self._ms)
        if n < 2:
            val = round(self._ms[0], 2) if n == 1 else None
            return {"count": n, "p50_ms": val, "p95_ms": val, "max_ms": val}
        cuts = quantiles(self._ms, n=100, method="inclusive")
        return {"count": n, "p50_ms": round(cuts[49], 2), "p95_ms": round(cuts[94], 2), "max_ms": round(max(self._ms), 2)}

    def detailed_summary(self, edges_ms: tuple[float, ...] = DEFAULT_EDGES_MS) -> dict:
        arr = list(self._ms)
        n = len(arr)
        if n == 0:
            bins = [
                {"bin": f"{int(edges_ms[i])}-{int(edges_ms[i + 1])}ms", "min_ms": edges_ms[i], "max_ms": edges_ms[i + 1], "count": 0}
                for i in range(len(edges_ms) - 1)
            ] + [{"bin": f"{int(edges_ms[-1])}+ms", "min_ms": edges_ms[-1], "max_ms": None, "count": 0}]
            return {"count": 0, "p50_ms": None, "p95_ms": None, "p99_ms": None, "max_ms": None, "mean_ms": None, "histogram": bins}

        if n == 1:
            v = round(arr[0], 2)
            p50 = p95 = p99 = vmax = vmean = v
        else:
            cuts = quantiles(arr, n=100, method="inclusive")
            p50 = round(cuts[49], 2)
            p95 = round(cuts[94], 2)
            p99 = round(cuts[98], 2)
            vmax = round(max(arr), 2)
            vmean = round(sum(arr) / n, 2)

        histogram = []
        for i in range(len(edges_ms) - 1):
            lo, hi = edges_ms[i], edges_ms[i + 1]
            cnt = sum(1 for x in arr if lo <= x < hi)
            histogram.append({"bin": f"{int(lo)}-{int(hi)}ms", "min_ms": lo, "max_ms": hi, "count": cnt})
        top_edge = edges_ms[-1]
        histogram.append({"bin": f"{int(top_edge)}+ms", "min_ms": top_edge, "max_ms": None, "count": sum(1 for x in arr if x >= top_edge)})
        return {
            "count": n,
            "p50_ms": p50,
            "p95_ms": p95,
            "p99_ms": p99,
            "max_ms": vmax,
            "mean_ms": vmean,
            "histogram": histogram,
        }


class TimingMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, tracker: LatencyTracker):
        super().__init__(app)
        self.tracker = tracker

    async def dispatch(self, request: Request, call_next):
        sid, is_new = resolve_session_id(request)
        request.state.session_id = sid
        start = time.perf_counter()
        response = await call_next(request)
        ms = (time.perf_counter() - start) * 1000
        if request.url.path.startswith("/api/") and request.url.path != "/api/metrics":
            self.tracker.add(ms)
        response.headers["X-Process-Time-ms"] = f"{ms:.2f}"
        response.headers["X-Session-Id"] = sid
        if is_new or request.cookies.get(SESSION_COOKIE_NAME) != sid:
            response.set_cookie(
                key=SESSION_COOKIE_NAME,
                value=sid,
                path="/",
                httponly=True,
                samesite="lax",
            )
        return response
