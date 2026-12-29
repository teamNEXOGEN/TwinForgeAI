"""Explainability helpers producing transparent reasons and stated assumptions."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any


def filter_past_maintenance(
    history: Iterable[Mapping[str, Any]],
    component: str,
    current_timestamp: str,
) -> list[Mapping[str, Any]]:
    """Return only maintenance records for `component` dated at or before `current_timestamp`."""
    return [
        record
        for record in history
        if record.get("component") == component
        and str(record.get("ts", "")) <= str(current_timestamp)
    ]


def build_reasons(
    component: str,
    state: Mapping[str, Any],
    fc: Mapping[str, Any],
    profile: Mapping[str, Any],
    history: Iterable[Mapping[str, Any]] = (),
) -> list[str]:
    """Assemble factual reasons from current state, causal history, forecast, and costs."""
    m = profile["maintenance"]
    c = state["components"][component]
    reasons = [
        f"health {c['health']}/100",
        f"anomaly score {c['anomaly_score']}",
        f"data quality {c['data_quality']}",
    ]

    past = filter_past_maintenance(history, component, state.get("timestamp", ""))
    if past:
        last = max(past, key=lambda h: str(h.get("ts", "")))
        reasons.append(f"last maintenance: {last['work']} on {str(last['ts'])[:10]}")
    else:
        reasons.append("no maintenance record for this component")

    if fc.get("status") == "degrading":
        risk = fc.get("risk_in_horizon")
        rul_h = fc.get("rul_h")
        rul_p20 = fc.get("rul_p20_h")
        rul_lo = fc.get("rul_low_h")
        rul_hi = fc.get("rul_high_h")
        if risk is not None:
            wait_cost = float(risk) * float(m["failure_cost"])
            reasons.append(
                f"cost units: repair now {m['repair_cost']}, expected if we wait {wait_cost:.0f}"
            )
        if rul_p20 is not None:
            reasons.append(f"decision RUL (P20): {float(rul_p20):.1f} h")
        dmode = fc.get("rul_display_mode")
        if dmode == "withheld" or fc.get("rul_reliable") is False or fc.get("reason") == "not_reliable":
            ooe = fc.get("out_of_envelope_score")
            ooe_txt = f" (out-of-envelope score {float(ooe):.2f})" if ooe is not None else ""
            reasons.append(f"RUL not reliable{ooe_txt}; inspect component directly")
        elif dmode == "lower_bound" and rul_lo is not None:
            reasons.append(f"RUL >= {float(rul_lo):.0f} h (lower bound; horizon beyond training range)")
        elif dmode == "trend":
            rate_h = fc.get("rate_per_h")
            reasons.append(f"beyond training horizon; trend rate +{float(rate_h or 0.0)*100:.2f}%/h")
        elif rul_h is not None and rul_lo is not None and rul_hi is not None:
            reasons.append(
                f"estimated RUL {float(rul_h):.0f} h (range {float(rul_lo):.0f}-{float(rul_hi):.0f})"
            )
        if risk is not None:
            horizon_h = profile["predict"]["horizon_h"]
            reasons.append(f"risk within {horizon_h} h: {float(risk):.0%}")
    else:
        rul_reason = fc.get("reason") or ("healthy" if float(c.get("index", 0.0) or 0.0) < 0.15 else "no_trend")
        reasons.append(f"RUL unavailable ({rul_reason}: no valid degradation trend)")

    return reasons


def explain_recommendation(recommendation: Mapping[str, Any]) -> dict[str, Any]:
    """Format a structured explanation payload with explicit cost/model assumptions."""
    return {
        "component": recommendation.get("component"),
        "action": recommendation.get("action"),
        "status": recommendation.get("status"),
        "reasons": list(recommendation.get("reasons", [])),
        "assumptions": [
            "cost units are abstract relative weights from config/profile, not currency",
            "RUL is returned as null with a reason code ('healthy' or 'no_trend') when no trend exists",
            "only maintenance records at or before current data timestamp are considered",
        ],
    }
