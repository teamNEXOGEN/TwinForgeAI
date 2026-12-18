"""High-resolution wall-clock timing helpers for sync and scenario latency checks."""

from __future__ import annotations

from collections.abc import Callable
import functools
import time
from typing import Any, TypeVar


T = TypeVar("T")


class Timer:
    """Context manager measuring elapsed wall-clock duration in milliseconds."""

    def __init__(self) -> None:
        self._start: float = 0.0
        self.elapsed_ms: float = 0.0

    def __enter__(self) -> Timer:
        self._start = time.perf_counter()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.elapsed_ms = (time.perf_counter() - self._start) * 1000.0


def measure_ms(fn: Callable[..., T], *args: Any, **kwargs: Any) -> tuple[T, float]:
    """Execute `fn(*args, **kwargs)` and return `(result, elapsed_ms)`."""
    with Timer() as timer:
        result = fn(*args, **kwargs)
    return result, timer.elapsed_ms


def timed(fn: Callable[..., T]) -> Callable[..., tuple[T, float]]:
    """Decorator wrapping a callable so it returns `(result, elapsed_ms)`."""

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> tuple[T, float]:
        return measure_ms(fn, *args, **kwargs)

    return wrapper
