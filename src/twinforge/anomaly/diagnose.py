"""Component and failure-mode diagnosis combining causal graph, rules, calibrated ML, hysteresis, and open-set checks."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from .causal import trace_causal_fault
from .classifier import CLASSIFIER_SIGNALS, FAULT_TO_COMPONENT, PumpFaultClassifier
from .failure_rules import PUMP_FAILURE_SIGNATURES, FailureSignature, match_failure_modes
from .sensor_fault import classify_sensor_vs_asset


class DiagnosisHysteresis:
    """Temporal hysteresis filter preventing early mode flips without delaying detection > 5 ticks.

    Rules:
    - Initial mode lock-in occurs after `confirm_ticks` consecutive consistent ticks (<= 3),
      or after `min_strong_ticks` (2) ticks when confidence >= `strong_posterior` with margin >= 0.30.
    - Explicit quality/spike/drift sensor faults switch immediately to avoid masking sensor failure.
    - Uncorroborated single-channel asset deviations wait `sensor_confirm_ticks` (3) before declaring
      `sensor_fault`, preventing a 1-tick sensor_fault -> asset_fault flip during fault onset.
    - Switching from an active locked mode to a challenger requires `switch_ticks` consecutive ticks
      OR challenger posterior exceeding current mode posterior by `switch_margin` with strong confidence.
    """

    def __init__(
        self,
        *,
        confirm_ticks: int = 2,
        switch_ticks: int = 6,
        switch_margin: float = 0.50,
        strong_posterior: float = 0.85,
        sensor_confirm_ticks: int = 5,
        unknown_confirm_ticks: int = 2,
    ) -> None:
        self.confirm_ticks = max(1, min(int(confirm_ticks), 5))
        self.switch_ticks = max(2, int(switch_ticks))
        self.switch_margin = float(switch_margin)
        self.strong_posterior = float(strong_posterior)
        self.sensor_confirm_ticks = max(1, int(sensor_confirm_ticks))
        self.unknown_confirm_ticks = max(1, int(unknown_confirm_ticks))
        self.reset()

    def reset(self) -> None:
        self.locked_mode: str | None = None
        self.locked_source: str | None = None
        self.locked_candidate: dict[str, Any] | None = None
        self.pending_mode: str | None = None
        self.pending_count: int = 0
        self.sensor_streak: int = 0
        self.clear_streak: int = 0

    def apply(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Filter raw single-tick diagnosis through temporal hysteresis."""
        out = dict(raw)
        raw_status = raw.get("status", "normal")
        raw_mode = raw.get("likely_failure_mode")

        # Handle sensor fault transition
        if raw_status == "sensor_fault":
            self.sensor_streak += 1
            self.clear_streak = 0
            if raw.get("_explicit_sensor_issue") or self.locked_mode == "sensor_fault" or self.sensor_streak >= self.sensor_confirm_ticks:
                self.locked_mode = "sensor_fault"
                self.locked_source = None
                self.locked_candidate = None
                self.pending_mode = None
                self.pending_count = 0
                out["hysteresis_locked"] = True
                return out
            # Transient single-channel uncorroborated deviation during early fault ramp: hold prior mode or defer
            if self.locked_mode is not None:
                out["status"] = "alert"
                out["likely_failure_mode"] = self.locked_mode
                out["likely_source"] = self.locked_source
                out["hysteresis_held"] = True
                return out
            out["status"] = "normal"
            out["likely_failure_mode"] = None
            out["likely_source"] = None
            out["hysteresis_pending"] = "sensor_fault"
            return out

        self.sensor_streak = 0

        # Normal state
        if raw_status == "normal" or not raw_mode:
            self.clear_streak += 1
            if self.locked_mode is not None and self.clear_streak < 3 and raw.get("_has_active_signals"):
                out["status"] = "alert"
                out["likely_failure_mode"] = self.locked_mode
                out["likely_source"] = self.locked_source
                out["hysteresis_held"] = True
                if not out.get("failure_candidates") and self.locked_candidate is not None:
                    cand = dict(self.locked_candidate)
                    out["failure_candidates"] = [cand]
                    out["top3_candidates"] = [cand]
                return out
            if self.clear_streak >= 3:
                self.reset()
            return out

        self.clear_streak = 0
        cands = list(raw.get("failure_candidates") or [])
        cand_map = {c["failure_mode"]: float(c.get("confidence", 0.0)) for c in cands}
        p_raw = cand_map.get(str(raw_mode), 0.0)
        p_second = max((v for m, v in cand_map.items() if m != raw_mode), default=0.0)

        if self.pending_mode == raw_mode:
            self.pending_count += 1
        else:
            self.pending_mode = str(raw_mode)
            self.pending_count = 1

        # 1) Initial lock-in
        if self.locked_mode is None:
            needed = self.unknown_confirm_ticks if raw_mode == "unknown_fault" else self.confirm_ticks
            strong_lock = (
                raw_mode != "unknown_fault"
                and self.pending_count >= 2
                and p_raw >= self.strong_posterior
                and (p_raw - p_second) >= 0.30
                and len((cands[0].get("matched_signals") if cands else []) or []) >= 2
            )
            if self.pending_count >= needed or strong_lock:
                self.locked_mode = str(raw_mode)
                self.locked_source = raw.get("likely_source")
                self.locked_candidate = cands[0] if cands else None
                out["hysteresis_locked"] = True
                return out

            out["status"] = "normal"
            out["likely_failure_mode"] = None
            out["likely_source"] = None
            out["hysteresis_pending"] = str(raw_mode)
            return out

        # 2) Already locked in: hold unless consecutive streak OR large posterior margin exceeded
        if raw_mode == self.locked_mode:
            self.locked_source = raw.get("likely_source") or self.locked_source
            if cands:
                self.locked_candidate = next((c for c in cands if c["failure_mode"] == self.locked_mode), self.locked_candidate)
            out["hysteresis_locked"] = True
            return out

        ml_map = raw.get("ml_probabilities") or {}
        ml_raw = float(ml_map.get(str(raw_mode), p_raw))
        ml_cur = float(ml_map.get(self.locked_mode, cand_map.get(self.locked_mode, 0.0)))
        margin_override = (
            raw_mode != "unknown_fault"
            and (ml_raw - ml_cur) >= self.switch_margin
            and ml_raw >= self.strong_posterior
            and self.pending_count >= 3
        )
        streak_override = self.pending_count >= (
            self.unknown_confirm_ticks if raw_mode == "unknown_fault" else self.switch_ticks
        )

        if streak_override or margin_override:
            self.locked_mode = str(raw_mode)
            self.locked_source = raw.get("likely_source")
            self.locked_candidate = cands[0] if cands else None
            out["hysteresis_locked"] = True
            return out

        # Hold current locked diagnosis and re-rank locked mode to the front for consistency
        out["likely_failure_mode"] = self.locked_mode
        out["likely_source"] = self.locked_source
        out["hysteresis_held"] = True
        reordered = [c for c in cands if c["failure_mode"] == self.locked_mode]
        if not reordered and self.locked_candidate is not None:
            reordered = [dict(self.locked_candidate)]
        reordered.extend(c for c in cands if c["failure_mode"] != self.locked_mode)
        out["failure_candidates"] = reordered[:3]
        out["top3_candidates"] = reordered[:3]
        return out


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
    hysteresis: DiagnosisHysteresis | None = None,
) -> dict[str, Any]:
    """Produce an explainable fault diagnosis with calibrated top-3 candidates, open-set check, and optional hysteresis."""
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
    explicit_sensor = bool(
        sensor_check.get("quality_issues")
        or sensor_check.get("spike_signals")
    )

    if sensor_check["is_sensor_fault"]:
        raw_res: dict[str, Any] = {
            "status": "sensor_fault",
            "likely_source": None,
            "likely_failure_mode": "sensor_fault",
            "faulty_sensors": faulty_list,
            "upstream_roots": causal["upstream_roots"],
            "propagation_chains": causal["propagation_chains"],
            "top_signals": top_signals,
            "failure_candidates": [],
            "top3_candidates": [],
            "open_set": False,
            "reasons": [
                sensor_check["reason"],
                "check or replace affected sensors before acting on asset alerts",
            ],
            "_explicit_sensor_issue": explicit_sensor,
        }
        return hysteresis.apply(raw_res) if hysteresis is not None else raw_res

    candidates = match_failure_modes(signed_z_clean, signatures=signatures)

    # Fuse calibrated ML fault-mode classifier probabilities and check Mahalanobis open-set distance
    present_cls_sigs = sum(
        1 for s in CLASSIFIER_SIGNALS if s in signed_z_clean and signed_z_clean[s] is not None and not np.isnan(float(signed_z_clean[s]))
    )
    ml_probs: dict[str, float] = {}
    open_set_info: dict[str, Any] | None = None
    has_active_signals = bool(active_components or top_signals)

    if (
        classifier is not None
        and classifier.is_fitted
        and present_cls_sigs >= 5
        and has_active_signals
    ):
        z_for_cls = {k: (0.0 if k in faulty_set else v) for k, v in signed_z.items()}
        ml_probs = classifier.predict_proba_dict(z_for_cls, z_std=z_std)
        open_set_info = classifier.detect_open_set(z_for_cls, z_std=z_std)

        by_mode = {c["failure_mode"]: dict(c) for c in candidates}
        for mode, prob in ml_probs.items():
            if mode == "normal":
                continue
            if mode in by_mode:
                rule_c = float(by_mode[mode]["confidence"])
                by_mode[mode]["rule_confidence"] = round(rule_c, 4)
                by_mode[mode]["ml_probability"] = round(prob, 4)
                by_mode[mode]["confidence"] = round(0.40 * rule_c + 0.60 * prob, 4)
            else:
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
                        "description": f"Calibrated ML pattern probability for {mode} ({prob:.0%}).",
                    }
        candidates = sorted(
            by_mode.values(),
            key=lambda item: (round(float(item["confidence"]), 4), len(item.get("matched_signals", []))),
            reverse=True,
        )

    # Open-set detection:
    # 1) Classifier Mahalanobis distance exceeds known fault clusters threshold
    # 2) Rule-only fallback: strong multi-signal asset anomaly with no known signature match
    rule_open_set = bool(
        classifier is None
        and has_active_signals
        and len(top_signals) >= 2
        and top_signals[0]["abs_z"] >= 3.0
        and not candidates
    )
    is_open_set = bool((open_set_info and open_set_info.get("is_unknown")) or rule_open_set)

    if is_open_set:
        nearest = (
            [
                {
                    "failure_mode": item["failure_mode"],
                    "likely_component": item["likely_component"],
                    "confidence": float(item.get("similarity", 0.0)),
                    "mahalanobis_distance": float(item["distance"]),
                    "matched_signals": [s["signal"] for s in top_signals],
                    "contradicting_signals": [],
                    "description": f"Nearest known analog (Mahalanobis distance {item['distance']:.2f}).",
                }
                for item in (open_set_info or {}).get("nearest", [])
            ]
            if open_set_info
            else []
        )
        top3 = nearest[:3]
        likely_source = causal["likely_source"] or (top3[0]["likely_component"] if top3 else None)
        dist_txt = (
            f" (Mahalanobis d_min={open_set_info['min_distance']:.2f} > threshold {open_set_info['threshold']:.2f})"
            if open_set_info and open_set_info.get("min_distance") is not None
            else ""
        )
        reasons = [
            f"unseen fault signature detected{dist_txt}; nearest known candidates reported",
        ]
        if top_signals:
            sig_desc = ", ".join(f"{s['signal']} {s['direction']} (z={s['z_score']:+.2f})" for s in top_signals)
            reasons.append(f"largest deviations: {sig_desc}")
        raw_res = {
            "status": "alert",
            "likely_source": likely_source,
            "likely_failure_mode": "unknown_fault",
            "open_set": True,
            "mahalanobis_min_distance": (open_set_info or {}).get("min_distance"),
            "mahalanobis_threshold": (open_set_info or {}).get("threshold"),
            "faulty_sensors": faulty_list,
            "upstream_roots": causal["upstream_roots"],
            "propagation_chains": causal["propagation_chains"],
            "top_signals": top_signals,
            "failure_candidates": top3,
            "top3_candidates": top3,
            "ml_probabilities": ml_probs,
            "reasons": reasons,
            "_has_active_signals": has_active_signals,
        }
        return hysteresis.apply(raw_res) if hysteresis is not None else raw_res

    top3 = candidates[:3]
    likely_source = causal["likely_source"]
    if top3:
        best_cand = top3[0]
        if likely_source is None or (
            best_cand["likely_component"] in active_components
            and (len(best_cand["matched_signals"]) >= 2 or float(best_cand.get("ml_probability", 0.0)) >= 0.60)
        ):
            likely_source = best_cand["likely_component"]

    likely_mode = top3[0]["failure_mode"] if top3 else None
    reasons = []
    if likely_source is not None:
        reasons.append(f"likely affected component is '{likely_source}'")
    if top3:
        top = top3[0]
        reasons.append(
            f"likely failure mode '{top['failure_mode']}' "
            f"(confidence {top['confidence']:.0%}): {top['description']}"
        )
    if top_signals:
        sig_desc = ", ".join(
            f"{s['signal']} {s['direction']} (z={s['z_score']:+.2f})" for s in top_signals
        )
        reasons.append(f"largest deviations: {sig_desc}")

    status = "alert" if (active_components or top3) else "normal"
    raw_res = {
        "status": status,
        "likely_source": likely_source,
        "likely_failure_mode": likely_mode,
        "open_set": False,
        "mahalanobis_min_distance": (open_set_info or {}).get("min_distance"),
        "mahalanobis_threshold": (open_set_info or {}).get("threshold"),
        "faulty_sensors": faulty_list,
        "upstream_roots": causal["upstream_roots"],
        "propagation_chains": causal["propagation_chains"],
        "top_signals": top_signals,
        "failure_candidates": top3,
        "top3_candidates": top3,
        "ml_probabilities": ml_probs,
        "reasons": reasons,
        "_has_active_signals": has_active_signals,
    }
    return hysteresis.apply(raw_res) if hysteresis is not None else raw_res
