"""Request timing middleware: feeds the latency numbers shown on the Evaluation page."""
from __future__ import annotations

import time
from collections import deque
from statistics import quantiles

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request


class LatencyTracker:
    """Keeps the last N request durations (ms) and reports percentiles."""

    def __init__(self, size: int = 2000):
        self._ms: deque[float] = deque(maxlen=size)

    def add(self, ms: float) -> None:
        self._ms.append(ms)

    def summary(self) -> dict:
        n = len(self._ms)
        if n < 2:
            return {"count": n, "p50_ms": None, "p95_ms": None, "max_ms": None}
        cuts = quantiles(self._ms, n=100, method="inclusive")
        return {"count": n, "p50_ms": round(cuts[49], 2), "p95_ms": round(cuts[94], 2), "max_ms": round(max(self._ms), 2)}


class TimingMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, tracker: LatencyTracker):
        super().__init__(app)
        self.tracker = tracker

    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        ms = (time.perf_counter() - start) * 1000
        if request.url.path.startswith("/api/") and request.url.path != "/api/metrics":
            self.tracker.add(ms)
        response.headers["X-Process-Time-ms"] = f"{ms:.2f}"
        return response
