"""Component and failure-mode diagnosis combining causal graph, signal patterns, and sensor checks."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from .causal import trace_causal_fault
from .classifier import CLASSIFIER_SIGNALS, FAULT_TO_COMPONENT, PumpFaultClassifier
from .failure_rules import PUMP_FAILURE_SIGNATURES, FailureSignature, match_failure_modes
from .sensor_fault import classify_sensor_vs_asset


def top_deviating_signals(
    signed_z: Mapping[str, float],
    limit: int = 3,
    min_abs_z: float = 1.5,
) -> list[dict[str, Any]]:
    """Return the signals with the largest absolute z-scores and their direction."""
    items: list[dict[str, Any]] = []
    for sig, val in signed_z.items():
        if val is None or np.isnan(val):
            continue
        fval = float(val)
        if abs(fval) < min_abs_z:
            continue
        items.append(
            {
                "signal": sig,
                "z_score": round(fval, 3),
                "abs_z": round(abs(fval), 3),
                "direction": "high" if fval > 0 else "low",
            }
        )
    items.sort(key=lambda item: item["abs_z"], reverse=True)
    return items[:limit]


def diagnose_fault(
    active_components: Sequence[str],
    signed_z: Mapping[str, float],
    profile: Mapping[str, Any],
    quality_flags: Mapping[str, str] | None = None,
    spike_flags: Mapping[str, bool] | None = None,
    signatures: tuple[FailureSignature, ...] = PUMP_FAILURE_SIGNATURES,
    classifier: PumpFaultClassifier | None = None,
    z_std: Mapping[str, float] | None = None,
    drift_signals: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Produce an explainable fault diagnosis (always framed as 'likely', never 'proven')."""
    sensor_check = classify_sensor_vs_asset(
        signed_z=signed_z,
        quality_flags=quality_flags,
        spike_flags=spike_flags,
        z_threshold=2.4 if active_components else 3.0,
        z_std=z_std,
        drift_signals=drift_signals,
    )
    causal = trace_causal_fault(active_components, profile=profile)
    faulty_list = list(sensor_check["faulty_sensors"])
    faulty_set = set(faulty_list)
    signed_z_clean = (
        {k: (float("nan") if k in faulty_set else v) for k, v in signed_z.items()}
        if faulty_set
        else signed_z
    )
    top_signals = top_deviating_signals(signed_z_clean if not sensor_check["is_sensor_fault"] else signed_z)

    if sensor_check["is_sensor_fault"]:
        return {
            "status": "sensor_fault",
            "likely_source": None,
            "likely_failure_mode": "sensor_fault",
            "faulty_sensors": faulty_list,
            "upstream_roots": causal["upstream_roots"],
            "propagation_chains": causal["propagation_chains"],
            "top_signals": top_signals,
            "failure_candidates": [],
            "reasons": [
                sensor_check["reason"],
                "check or replace affected sensors before acting on asset alerts",
            ],
        }

    candidates = match_failure_modes(signed_z_clean, signatures=signatures)

    # Fuse ML fault-mode classifier probabilities when full pump telemetry is present.
    present_cls_sigs = sum(
        1 for s in CLASSIFIER_SIGNALS if s in signed_z_clean and signed_z_clean[s] is not None and not np.isnan(float(signed_z_clean[s]))
    )
    ml_probs: dict[str, float] = {}
    if (
        classifier is not None
        and classifier.is_fitted
        and present_cls_sigs >= 5
        and (active_components or top_signals)
    ):
        z_for_cls = {k: (0.0 if k in faulty_set else v) for k, v in signed_z.items()}
        ml_probs = classifier.predict_proba_dict(z_for_cls, z_std=z_std)
        by_mode = {c["failure_mode"]: dict(c) for c in candidates}
        for mode, prob in ml_probs.items():
            if mode == "normal":
                continue
            if mode in by_mode:
                rule_c = float(by_mode[mode]["confidence"])
                by_mode[mode]["rule_confidence"] = round(rule_c, 4)
                by_mode[mode]["ml_probability"] = round(prob, 4)
                by_mode[mode]["confidence"] = round(0.40 * rule_c + 0.60 * prob, 4)
            elif prob >= 0.25:
                comp = FAULT_TO_COMPONENT.get(mode)
                if comp is not None:
                    by_mode[mode] = {
                        "failure_mode": mode,
                        "likely_component": comp,
                        "confidence": round(0.60 * prob, 4),
                        "rule_confidence": 0.0,
                        "ml_probability": round(prob, 4),
                        "matched_signals": [s["signal"] for s in top_signals],
                        "contradicting_signals": [],
                        "description": f"ML pattern match for {mode} ({prob:.0%} probability).",
                    }
        candidates = sorted(
            by_mode.values(),
            key=lambda item: (round(float(item["confidence"]), 4), len(item.get("matched_signals", []))),
            reverse=True,
        )

    likely_source = causal["likely_source"]
    if candidates:
        best_cand = candidates[0]
        if likely_source is None or (
            best_cand["likely_component"] in active_components
            and (len(best_cand["matched_signals"]) >= 2 or float(best_cand.get("ml_probability", 0.0)) >= 0.60)
        ):
            likely_source = best_cand["likely_component"]

    likely_mode = candidates[0]["failure_mode"] if candidates else None
    reasons: list[str] = []
    if likely_source is not None:
        reasons.append(f"likely affected component is '{likely_source}'")
    if candidates:
        top = candidates[0]
        reasons.append(
            f"likely failure mode '{top['failure_mode']}' "
            f"(confidence {top['confidence']:.0%}): {top['description']}"
        )
    if top_signals:
        sig_desc = ", ".join(
            f"{s['signal']} {s['direction']} (z={s['z_score']:+.2f})" for s in top_signals
        )
        reasons.append(f"largest deviations: {sig_desc}")

    status = "alert" if (active_components or candidates) else "normal"
    return {
        "status": status,
        "likely_source": likely_source,
        "likely_failure_mode": likely_mode,
        "faulty_sensors": faulty_list,
        "upstream_roots": causal["upstream_roots"],
        "propagation_chains": causal["propagation_chains"],
        "top_signals": top_signals,
        "failure_candidates": candidates,
        "ml_probabilities": ml_probs,
        "reasons": reasons,
    }
