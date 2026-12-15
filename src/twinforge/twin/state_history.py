"""Bounded rolling history of digital-twin snapshots for charts, audit, and replay."""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping
from copy import deepcopy
from typing import Any


class StateHistory:
    """In-memory bounded timeline of twin state snapshots (default 500 points)."""

    def __init__(self, max_len: int = 500):
        if max_len <= 0:
            raise ValueError("max_len must be positive")
        self.max_len = int(max_len)
        self._records: deque[dict[str, Any]] = deque(maxlen=self.max_len)

    def append(self, snapshot: Mapping[str, Any]) -> None:
        """Append a deep copy of a snapshot to the rolling history."""
        self._records.append(deepcopy(dict(snapshot)))

    def latest(self) -> dict[str, Any] | None:
        """Return the most recent snapshot, or None if empty."""
        return deepcopy(self._records[-1]) if self._records else None

    def since(self, timestamp: str) -> list[dict[str, Any]]:
        """Return snapshots with timestamp >= `timestamp`."""
        return [deepcopy(r) for r in self._records if str(r.get("timestamp", "")) >= timestamp]

    def component_series(
        self,
        component: str,
        field: str = "health",
    ) -> list[dict[str, Any]]:
        """Extract `(timestamp, value)` points for a component field."""
        series: list[dict[str, Any]] = []
        for snap in self._records:
            comp = snap.get("components", {}).get(component)
            if comp is not None and field in comp:
                series.append({"timestamp": snap.get("timestamp"), "value": comp[field]})
        return series

    def signal_series(self, signal: str) -> list[dict[str, Any]]:
        """Extract `(timestamp, value, expected, quality)` points for a signal."""
        series: list[dict[str, Any]] = []
        for snap in self._records:
            sig = snap.get("signals", {}).get(signal)
            if sig is not None:
                series.append(
                    {
                        "timestamp": snap.get("timestamp"),
                        "value": sig.get("value"),
                        "expected": sig.get("expected"),
                        "quality": sig.get("quality"),
                    }
                )
        return series

    def to_list(self) -> list[dict[str, Any]]:
        """Return all stored snapshots in chronological order."""
        return [deepcopy(r) for r in self._records]

    def clear(self) -> None:
        """Clear all stored snapshots."""
        self._records.clear()

    def __len__(self) -> int:
        return len(self._records)
