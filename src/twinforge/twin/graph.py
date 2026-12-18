"""Pump component dependency graph and upstream-first fault localization helpers."""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping, Sequence
from typing import Any


# Centrifugal water pump dependency graph (Repo Tree PDF page 3):
# motor -> coupling -> shaft -> {bearing, impeller, mechanical_seal}
# impeller -> {volute_casing, wear_rings}
# suction_line -> impeller
PUMP_DEPENDENCY_GRAPH: dict[str, list[str]] = {
    "motor": ["coupling"],
    "coupling": ["shaft"],
    "shaft": ["bearing", "impeller", "mechanical_seal"],
    "bearing": [],
    "impeller": ["volute_casing", "wear_rings"],
    "volute_casing": [],
    "wear_rings": [],
    "mechanical_seal": [],
    "suction_line": ["impeller"],
}


class ComponentGraph:
    """Directed structural dependency graph between asset components."""

    def __init__(self, adjacency: Mapping[str, Sequence[str]] | None = None):
        raw = adjacency if adjacency is not None else PUMP_DEPENDENCY_GRAPH
        self.downstream: dict[str, list[str]] = {k: list(v) for k, v in raw.items()}
        self.upstream: dict[str, list[str]] = {k: [] for k in self.downstream}
        for src, targets in self.downstream.items():
            for dst in targets:
                self.upstream.setdefault(dst, []).append(src)
                self.downstream.setdefault(dst, [])

    @classmethod
    def from_profile(cls, profile: Mapping[str, Any]) -> ComponentGraph:
        """Construct a ComponentGraph from `profile['components'][c]['feeds']`."""
        adj = {
            comp: list(spec.get("feeds", []))
            for comp, spec in profile.get("components", {}).items()
        }
        return cls(adj)

    def ancestors(self, component: str) -> list[str]:
        """Return all upstream components feeding `component`."""
        visited: list[str] = []
        seen = {component}
        queue = deque(self.upstream.get(component, []))
        while queue:
            node = queue.popleft()
            if node in seen:
                continue
            seen.add(node)
            visited.append(node)
            queue.extend(self.upstream.get(node, []))
        return visited

    def descendants(self, component: str) -> list[str]:
        """Return all downstream components fed by `component`."""
        visited: list[str] = []
        seen = {component}
        queue = deque(self.downstream.get(component, []))
        while queue:
            node = queue.popleft()
            if node in seen:
                continue
            seen.add(node)
            visited.append(node)
            queue.extend(self.downstream.get(node, []))
        return visited

    def most_upstream(self, active_components: Sequence[str]) -> list[str]:
        """Filter active components to those without an active upstream feeder."""
        active = list(dict.fromkeys(active_components))
        active_set = set(active)
        roots = [
            comp
            for comp in active
            if not (set(self.ancestors(comp)) & active_set)
        ]
        return roots or active
