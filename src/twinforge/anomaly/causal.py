"""Causal fault tracing across dependent pump components."""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping, Sequence
from typing import Any


# Default centrifugal water pump dependency graph (PDF page 3):
# motor -> coupling -> shaft -> {bearing, impeller, mechanical_seal}
# impeller -> {volute_casing, wear_rings}
# suction_line -> impeller
DEFAULT_PUMP_GRAPH: dict[str, list[str]] = {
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


def build_dependency_graph(profile: Mapping[str, Any] | None = None) -> dict[str, list[str]]:
    """Build directed feeds adjacency map from an asset profile or pump default."""
    if profile and "components" in profile:
        return {
            comp: list(spec.get("feeds", []))
            for comp, spec in profile["components"].items()
        }
    return {k: list(v) for k, v in DEFAULT_PUMP_GRAPH.items()}


def upstream_components(component: str, graph: Mapping[str, Sequence[str]]) -> list[str]:
    """Return all upstream components that directly or transitively feed `component`."""
    reverse: dict[str, list[str]] = {}
    for src, targets in graph.items():
        for dst in targets:
            reverse.setdefault(dst, []).append(src)

    visited: list[str] = []
    seen = {component}
    queue = deque(reverse.get(component, []))
    while queue:
        node = queue.popleft()
        if node in seen:
            continue
        seen.add(node)
        visited.append(node)
        queue.extend(reverse.get(node, []))
    return visited


def trace_propagation(
    root: str,
    active_components: Sequence[str],
    graph: Mapping[str, Sequence[str]],
) -> list[str]:
    """Trace downstream active components reachable from `root` in BFS order."""
    active_set = set(active_components)
    chain: list[str] = []
    seen: set[str] = set()
    queue = deque([root])

    while queue:
        node = queue.popleft()
        if node in seen:
            continue
        seen.add(node)
        if node in active_set:
            chain.append(node)
        for nxt in graph.get(node, []):
            if nxt not in seen:
                queue.append(nxt)
    return chain


def trace_causal_fault(
    active_components: Sequence[str],
    profile: Mapping[str, Any] | None = None,
    graph: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, Any]:
    """Identify most upstream alarming roots and downstream propagation chains.

    Follows the blueprint/PS diagnosis rule: if a part and its upstream part both
    alarm, report the upstream part first as the likely source.
    """
    active = list(dict.fromkeys(active_components))
    adj = {k: list(v) for k, v in graph.items()} if graph is not None else build_dependency_graph(profile)

    if not active:
        return {
            "likely_source": None,
            "upstream_roots": [],
            "downstream_affected": [],
            "propagation_chains": [],
            "explanation": "no active component alerts",
        }

    active_set = set(active)
    roots: list[str] = []
    for comp in active:
        ancestors = set(upstream_components(comp, adj))
        if not (ancestors & active_set):
            roots.append(comp)

    if not roots:
        roots = [active[0]]

    chains = [trace_propagation(root, active, adj) for root in roots]
    downstream = [comp for comp in active if comp not in roots]
    primary = roots[0]

    if downstream:
        explanation = (
            f"likely upstream source is '{primary}' "
            f"(downstream alarming components: {', '.join(downstream)})"
        )
    else:
        explanation = f"likely source is '{primary}' (no upstream alarming dependency)"

    return {
        "likely_source": primary,
        "upstream_roots": roots,
        "downstream_affected": downstream,
        "propagation_chains": chains,
        "explanation": explanation,
    }
