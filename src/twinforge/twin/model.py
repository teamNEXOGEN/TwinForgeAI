"""Digital twin state object and single causal update() entrypoint."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
import math
from typing import Any

from .components import ComponentState


@dataclass
class TwinState:
    """Synchronized virtual representation of the monitored asset."""

    asset_id: str
    timestamp: str = ""
    load: float | None = None
    ambient: float | None = None
    status: str = "normal"
    status_reason: str = "normal"
    signals: dict[str, dict[str, Any]] = field(default_factory=dict)
    components: dict[str, ComponentState] = field(default_factory=dict)

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-serializable snapshot dictionary of the twin state."""
        return asdict(self)


def _num(v: Any) -> float | None:
    if v is None:
        return None
    fval = float(v)
    return None if math.isnan(fval) else round(fval, 4)


def update(
    state: TwinState,
    row: Mapping[str, Any],
    flags: Mapping[str, str],
    expected: Mapping[str, Any],
    scores: Mapping[str, Any],
    alerts: Mapping[str, Any],
    index: Mapping[str, Any],
    profile: Mapping[str, Any],
) -> TwinState:
    """Update the TwinState in-place from the latest preprocessed & scored batch row."""
    ts = row["timestamp"]
    state.timestamp = ts.isoformat() if hasattr(ts, "isoformat") else str(ts)

    state.load = _num(row.get("load"))
    amb_val = row["ambient"] if "ambient" in row else row.get("ambient_temp")
    state.ambient = _num(amb_val)

    for sig in profile["signals"]:
        exp_val = expected[sig] if sig in expected else None
        state.signals[sig] = {
            "value": _num(row.get(sig)),
            "quality": flags.get(sig, "missing"),
            "expected": _num(exp_val),
        }

    context_signals = list(profile.get("context", []))
    dead_flags = {"missing", "stuck", "out_of_range"}
    for comp, spec in profile["components"].items():
        c = state.components.setdefault(comp, ComponentState())
        comp_signals = list(spec.get("signals", []))
        bad = sum(flags.get(s, "missing") != "ok" for s in comp_signals + context_signals)
        usable = any(flags.get(s) == "ok" for s in comp_signals)
        all_raw_dead = bool(comp_signals) and all(flags.get(s, "missing") in dead_flags for s in comp_signals)
        context_ok = all(flags.get(s) == "ok" for s in context_signals)

        if not context_ok or all_raw_dead:
            # Keep previous health when raw telemetry is physically unusable/missing.
            c.data_quality, c.alert = "unknown", False
            c.role, c.role_reason = "healthy", None
            continue

        idx_val = index.get(comp) if isinstance(index, Mapping) else index[comp]
        if not usable or idx_val is None or math.isnan(float(idx_val)):
            # Component depends only on soft-masked (e.g. drifting) sensors: hold last-good health.
            c.data_quality, c.alert = "reduced", False
            c.role, c.role_reason = "healthy", None
            continue

        c.data_quality = "reduced" if bad else "ok"
        c.index = round(float(idx_val), 4)
        c.health = round(100.0 * max(0.0, 1.0 - c.index), 1)

        score_val = scores.get(comp) if isinstance(scores, Mapping) else scores[comp]
        if score_val is not None and not math.isnan(float(score_val)):
            c.anomaly_score = round(float(score_val), 2)

        alert_val = alerts.get(comp) if isinstance(alerts, Mapping) else alerts[comp]
        c.alert = bool(alert_val)
        if not c.alert:
            c.role, c.role_reason = "healthy", None

    return state
