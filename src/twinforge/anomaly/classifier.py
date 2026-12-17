"""ML fault-mode classifier on standardized residuals for all 9 centrifugal pump faults."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from ..utils.model_io import safe_joblib_load
from .failure_rules import PUMP_FAILURE_SIGNATURES

FAULT_TO_COMPONENT: dict[str, str] = {
    sig.name: sig.component for sig in PUMP_FAILURE_SIGNATURES
}
FAULT_TO_COMPONENT.update(
    {
        "coupling_looseness": "coupling",
        "volute_erosion": "volute_casing",
        "wear_ring_clearance": "wear_rings",
        "suction_blockage": "suction_line",
        "shaft_misalignment": "shaft",
    }
)

CLASSIFIER_SIGNALS: tuple[str, ...] = (
    "vibration",
    "bearing_temp",
    "motor_temp",
    "suction_pressure",
    "discharge_pressure",
    "flow_rate",
    "rpm",
    "motor_current",
    "seal_leakage",
)


def extract_fault_features(
    signed_z: Mapping[str, float],
    z_std: Mapping[str, float] | None = None,
) -> np.ndarray:
    """Extract fixed-order feature vector from signed z-scores and optional trailing volatility."""
    z_vals = []
    z_map: dict[str, float] = {}
    for sig in CLASSIFIER_SIGNALS:
        v = signed_z.get(sig)
        fv = 0.0 if v is None or np.isnan(float(v)) else float(v)
        z_map[sig] = fv
        z_vals.append(fv)

    # Normalize shape vector so classification depends on direction & relative ratio across severities.
    norm = float(np.linalg.norm(z_vals))
    denom = max(norm, 1.0)
    unit_vals = [v / denom for v in z_vals]

    std_vals = []
    for sig in ("vibration", "rpm", "flow_rate", "discharge_pressure"):
        sv = z_std.get(sig) if z_std else 0.0
        fsv = 0.0 if sv is None or np.isnan(float(sv)) else float(sv)
        std_vals.append(fsv / denom)

    # Pairwise physical discriminators (dimensionless ratios)
    dp_vs_flow = unit_vals[4] - unit_vals[5]  # discharge_pressure vs flow_rate
    vib_vs_btemp = unit_vals[0] - unit_vals[1]
    suct_vs_vib = unit_vals[3] + unit_vals[0]
    ratios = [dp_vs_flow, vib_vs_btemp, suct_vs_vib]

    return np.asarray(z_vals + unit_vals + std_vals + ratios, dtype=float)


class PumpFaultClassifier:
    """Trained multi-class classifier distinguishing all 9 pump fault modes."""

    def __init__(self, random_state: int = 42):
        self.random_state = int(random_state)
        self.model = HistGradientBoostingClassifier(
            max_iter=150,
            max_depth=6,
            learning_rate=0.08,
            min_samples_leaf=20,
            random_state=self.random_state,
        )
        self.classes_: list[str] = []
        self.is_fitted = False

    def fit(self, X: np.ndarray, y: list[str] | np.ndarray) -> PumpFaultClassifier:
        """Fit classifier on causal residual feature vectors."""
        self.model.fit(X, y)
        self.classes_ = [str(c) for c in self.model.classes_]
        self.is_fitted = True
        return self

    def predict_proba_dict(
        self,
        signed_z: Mapping[str, float],
        z_std: Mapping[str, float] | None = None,
    ) -> dict[str, float]:
        """Return sorted probability mapping across learned fault modes."""
        if not self.is_fitted:
            raise RuntimeError("PumpFaultClassifier must be fitted before prediction")
        vec = extract_fault_features(signed_z, z_std=z_std).reshape(1, -1)
        probs = self.model.predict_proba(vec)[0]
        ranked = sorted(
            ((cls, float(p)) for cls, p in zip(self.classes_, probs)),
            key=lambda item: item[1],
            reverse=True,
        )
        return {cls: round(p, 4) for cls, p in ranked}

    def save(self, model_dir: str | Path) -> Path:
        """Persist trained classifier to disk."""
        out_path = Path(model_dir) / "fault_classifier.joblib"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "random_state": self.random_state,
                "model": self.model,
                "classes_": self.classes_,
            },
            out_path,
        )
        return out_path

    @classmethod
    def load(cls, model_dir: str | Path) -> PumpFaultClassifier | None:
        """Load persisted classifier if available and compatible, else return None."""
        payload = safe_joblib_load(Path(model_dir) / "fault_classifier.joblib")
        if not isinstance(payload, dict) or "model" not in payload or "classes_" not in payload:
            return None
        obj = cls(random_state=int(payload.get("random_state", 42)))
        obj.model = payload["model"]
        obj.classes_ = list(payload["classes_"])
        obj.is_fitted = True
        return obj


def trailing_z_std(
    residuals: pd.DataFrame,
    sigma: Mapping[str, float],
    window: int = 30,
) -> dict[str, float]:
    """Compute causal trailing standard deviation of standardized residuals."""
    tail = residuals.tail(window)
    out: dict[str, float] = {}
    for sig in CLASSIFIER_SIGNALS:
        if sig in tail.columns and sig in sigma:
            arr = pd.to_numeric(tail[sig], errors="coerce").dropna().to_numpy(dtype=float)
            if len(arr) >= 5:
                out[sig] = float(np.std(arr) / max(float(sigma[sig]), 1e-6))
            else:
                out[sig] = 0.0
        else:
            out[sig] = 0.0
    return out
