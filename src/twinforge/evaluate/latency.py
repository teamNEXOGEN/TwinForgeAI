"""Latency measurement and NFR target verification (sync < 1 s, what-if < 2 s)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
import time
from typing import Any

import numpy as np


def latency_summary(
    latencies_ms: Sequence[float] | np.ndarray,
    target_ms: float | None = None,
) -> dict[str, float | int | bool | None]:
    """Compute median, mean, 95th percentile, and worst latency in milliseconds."""
    arr = np.asarray(latencies_ms, dtype=float)
    if arr.size == 0:
        return {
            "count": 0,
            "min_ms": None,
            "median_ms": None,
            "mean_ms": None,
            "p95_ms": None,
            "worst_ms": None,
            "target_ms": float(target_ms) if target_ms is not None else None,
            "within_target": None,
        }

    p95 = float(np.percentile(arr, 95))
    within_target = (p95 <= float(target_ms)) if target_ms is not None else None
    return {
        "count": int(arr.size),
        "min_ms": float(np.min(arr)),
        "median_ms": float(np.median(arr)),
        "mean_ms": float(np.mean(arr)),
        "p95_ms": p95,
        "worst_ms": float(np.max(arr)),
        "target_ms": float(target_ms) if target_ms is not None else None,
        "within_target": within_target,
    }


def measure_latency(
    fn: Callable[..., Any],
    *args: Any,
    iterations: int = 100,
    warmup: int = 5,
    target_ms: float | None = None,
    **kwargs: Any,
) -> dict[str, float | int | bool | None]:
    """Benchmark a callable over repeated runs and report latency percentiles."""
    if iterations <= 0:
        raise ValueError("iterations must be positive")
    if warmup < 0:
        raise ValueError("warmup must be non-negative")

    for _ in range(warmup):
        fn(*args, **kwargs)

    timings_ms: list[float] = []
    for _ in range(iterations):
        start = time.perf_counter()
        fn(*args, **kwargs)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        timings_ms.append(elapsed_ms)

    return latency_summary(timings_ms, target_ms=target_ms)


def check_latency_targets(
    sync_latencies_ms: Sequence[float] | np.ndarray,
    whatif_latencies_ms: Sequence[float] | np.ndarray,
    sync_target_ms: float = 1000.0,
    whatif_target_ms: float = 2000.0,
) -> dict[str, Any]:
    """Check both Section 1.10 latency targets (sync < 1000 ms, what-if < 2000 ms)."""
    sync = latency_summary(sync_latencies_ms, target_ms=sync_target_ms)
    whatif = latency_summary(whatif_latencies_ms, target_ms=whatif_target_ms)
    all_passed = bool(sync["within_target"] is True and whatif["within_target"] is True)
    return {
        "sync_latency": sync,
        "whatif_response": whatif,
        "all_passed": all_passed,
    }
