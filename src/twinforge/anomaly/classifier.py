"""ML fault-mode classifier with probability calibration and Mahalanobis open-set detection."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from sklearn.ensemble import HistGradientBoostingClassifier

from ..evaluate.calibration import brier_score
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
    for sig in CLASSIFIER_SIGNALS:
        v = signed_z.get(sig)
        fv = 0.0 if v is None or np.isnan(float(v)) else float(v)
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


def _apply_temperature(probs: np.ndarray, temperature: float) -> np.ndarray:
    t = max(float(temperature), 0.1)
    clipped = np.clip(np.asarray(probs, dtype=float), 1e-7, 1.0)
    logits = np.log(clipped) / t
    logits = logits - np.max(logits, axis=1, keepdims=True)
    exp_l = np.exp(logits)
    return exp_l / np.sum(exp_l, axis=1, keepdims=True)


def _multiclass_brier(probs: np.ndarray, y_idx: np.ndarray, n_classes: int) -> float:
    one_hot = np.eye(n_classes, dtype=float)[y_idx]
    return float(np.mean(np.sum((probs - one_hot) ** 2, axis=1)))


class PumpFaultClassifier:
    """Calibrated multi-class classifier across 9 pump faults with Mahalanobis open-set detection."""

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
        self.temperature_: float = 1.0
        self.calibration_metrics_: dict[str, Any] = {}
        self.cluster_means_: dict[str, np.ndarray] = {}
        self.cluster_inv_covs_: dict[str, np.ndarray] = {}
        self.mahalanobis_threshold_: float = 7.5
        self.is_fitted = False

    def _fit_mahalanobis_clusters(self, X: np.ndarray, y_arr: np.ndarray) -> None:
        unit_X = np.asarray(X[:, 9:18], dtype=float)
        self.cluster_means_ = {}
        self.cluster_inv_covs_ = {}
        dists_in: list[float] = []
        for cls in sorted(set(str(c) for c in y_arr)):
            if cls == "normal":
                continue
            mask = y_arr == cls
            U = unit_X[mask]
            if len(U) == 0:
                continue
            mu = np.mean(U, axis=0)
            if len(U) >= 2:
                cov = np.cov(U, rowvar=False)
                cov_reg = 0.90 * cov + 0.10 * np.eye(U.shape[1], dtype=float)
            else:
                cov_reg = 0.10 * np.eye(U.shape[1], dtype=float)
            inv_cov = np.linalg.pinv(cov_reg)
            self.cluster_means_[cls] = mu
            self.cluster_inv_covs_[cls] = inv_cov
            diff = U - mu
            d = np.sqrt(np.maximum(0.0, np.sum((diff @ inv_cov) * diff, axis=1)))
            dists_in.extend(d.tolist())

        if dists_in:
            arr = np.asarray(dists_in, dtype=float)
            self.mahalanobis_threshold_ = round(
                float(max(np.percentile(arr, 99.5) + 1.5, np.max(arr) * 1.15, 5.5)),
                4,
            )

    def fit(self, X: np.ndarray, y: list[str] | np.ndarray) -> PumpFaultClassifier:
        """Fit classifier and open-set Mahalanobis cluster statistics on causal features."""
        y_arr = np.asarray([str(lbl) for lbl in y])
        self.model.fit(X, y_arr)
        self.classes_ = [str(c) for c in self.model.classes_]
        self.temperature_ = 1.0
        self.calibration_metrics_ = {}
        self._fit_mahalanobis_clusters(np.asarray(X, dtype=float), y_arr)
        self.is_fitted = True
        return self

    def calibrate(self, X_val: np.ndarray, y_val: list[str] | np.ndarray) -> PumpFaultClassifier:
        """Fit temperature scaling on held-out validation samples and refine open-set threshold."""
        if not self.is_fitted:
            raise RuntimeError("PumpFaultClassifier must be fitted before calibration")

        X_v = np.asarray(X_val, dtype=float)
        y_arr = np.asarray([str(lbl) for lbl in y_val])
        cls_to_idx = {c: i for i, c in enumerate(self.classes_)}
        keep_mask = np.array([lbl in cls_to_idx for lbl in y_arr], dtype=bool)
        X_v = X_v[keep_mask]
        y_arr = y_arr[keep_mask]
        y_idx = np.asarray([cls_to_idx[lbl] for lbl in y_arr], dtype=int)

        raw_probs = np.asarray(self.model.predict_proba(X_v), dtype=float)
        n_classes = len(self.classes_)
        raw_brier = _multiclass_brier(raw_probs, y_idx, n_classes)

        def _loss(temp: float) -> float:
            scaled = _apply_temperature(raw_probs, temp)
            nll = -float(np.mean(np.log(np.clip(scaled[np.arange(len(y_idx)), y_idx], 1e-7, 1.0))))
            brier = _multiclass_brier(scaled, y_idx, n_classes)
            return nll + 0.5 * brier

        opt = minimize_scalar(_loss, bounds=(0.25, 10.0), method="bounded")
        best_t = float(opt.x) if opt.success else 1.0
        cal_probs = _apply_temperature(raw_probs, best_t)
        cal_brier = _multiclass_brier(cal_probs, y_idx, n_classes)

        if cal_brier > raw_brier + 1e-6:
            best_t = 1.0
            cal_probs = raw_probs
            cal_brier = raw_brier

        self.temperature_ = round(best_t, 4)

        # Calibrate Mahalanobis open-set threshold on held-out in-distribution fault samples
        val_fault_dists: list[float] = []
        unit_v = X_v[:, 9:18]
        for row_u, lbl in zip(unit_v, y_arr):
            if lbl == "normal" or lbl not in self.cluster_means_:
                continue
            diff = row_u - self.cluster_means_[lbl]
            d = float(np.sqrt(max(0.0, float(diff @ self.cluster_inv_covs_[lbl] @ diff))))
            val_fault_dists.append(d)
        if val_fault_dists:
            v_arr = np.asarray(val_fault_dists, dtype=float)
            self.mahalanobis_threshold_ = round(
                float(max(self.mahalanobis_threshold_, np.percentile(v_arr, 99.5) + 1.5, np.max(v_arr) * 1.15)),
                4,
            )

        # Top-1 correctness Brier check on held-out validation predictions
        pred_top_idx = np.argmax(cal_probs, axis=1)
        pred_top_p = np.max(cal_probs, axis=1)
        raw_top_p = np.max(raw_probs, axis=1)
        correct = (pred_top_idx == y_idx).astype(float)
        self.calibration_metrics_ = {
            "method": "temperature_scaling",
            "temperature": self.temperature_,
            "val_samples": int(len(y_idx)),
            "multiclass_brier_raw": round(raw_brier, 5),
            "multiclass_brier_calibrated": round(cal_brier, 5),
            "top_class_brier_raw": round(brier_score(raw_top_p, correct), 5),
            "top_class_brier_calibrated": round(brier_score(pred_top_p, correct), 5),
            "accuracy": round(float(np.mean(correct)), 4),
            "mahalanobis_threshold": self.mahalanobis_threshold_,
        }
        return self

    def predict_proba_dict(
        self,
        signed_z: Mapping[str, float],
        z_std: Mapping[str, float] | None = None,
    ) -> dict[str, float]:
        """Return sorted calibrated probability mapping across learned fault modes."""
        if not self.is_fitted:
            raise RuntimeError("PumpFaultClassifier must be fitted before prediction")
        vec = extract_fault_features(signed_z, z_std=z_std).reshape(1, -1)
        raw_probs = np.asarray(self.model.predict_proba(vec), dtype=float)
        cal_probs = _apply_temperature(raw_probs, self.temperature_)[0]
        ranked = sorted(
            ((cls, float(p)) for cls, p in zip(self.classes_, cal_probs)),
            key=lambda item: item[1],
            reverse=True,
        )
        return {cls: round(p, 4) for cls, p in ranked}

    def mahalanobis_distances(
        self,
        signed_z: Mapping[str, float],
        z_std: Mapping[str, float] | None = None,
    ) -> dict[str, float]:
        """Compute Mahalanobis distance of normalized residual vector to each known fault cluster."""
        if not self.cluster_means_:
            return {}
        vec = extract_fault_features(signed_z, z_std=z_std)
        u = vec[9:18]
        out: dict[str, float] = {}
        for cls, mu in self.cluster_means_.items():
            inv_cov = self.cluster_inv_covs_[cls]
            diff = u - mu
            dist = float(np.sqrt(max(0.0, float(diff @ inv_cov @ diff))))
            out[cls] = round(dist, 4)
        return out

    def detect_open_set(
        self,
        signed_z: Mapping[str, float],
        z_std: Mapping[str, float] | None = None,
        min_norm: float = 2.5,
    ) -> dict[str, Any]:
        """Return open-set decision when normalized residual direction is far from all known clusters."""
        vec = extract_fault_features(signed_z, z_std=z_std)
        norm = float(np.linalg.norm(vec[:9]))
        dists = self.mahalanobis_distances(signed_z, z_std=z_std)
        if not dists:
            return {
                "is_unknown": False,
                "min_distance": None,
                "threshold": self.mahalanobis_threshold_,
                "nearest": [],
                "distances": {},
            }
        ranked = sorted(dists.items(), key=lambda kv: kv[1])
        min_dist = float(ranked[0][1])
        is_unknown = bool(norm >= min_norm and min_dist > self.mahalanobis_threshold_)
        nearest = [
            {
                "failure_mode": cls,
                "likely_component": FAULT_TO_COMPONENT.get(cls),
                "distance": round(dist, 3),
                "similarity": round(float(np.exp(-0.2 * max(0.0, dist - 2.0))), 4),
            }
            for cls, dist in ranked[:3]
        ]
        return {
            "is_unknown": is_unknown,
            "min_distance": round(min_dist, 4),
            "threshold": self.mahalanobis_threshold_,
            "nearest": nearest,
            "distances": dists,
        }

    def save(self, model_dir: str | Path) -> Path:
        """Persist trained, calibrated classifier and open-set clusters to disk."""
        out_path = Path(model_dir) / "fault_classifier.joblib"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "random_state": self.random_state,
                "model": self.model,
                "classes_": self.classes_,
                "temperature_": self.temperature_,
                "calibration_metrics_": self.calibration_metrics_,
                "cluster_means_": self.cluster_means_,
                "cluster_inv_covs_": self.cluster_inv_covs_,
                "mahalanobis_threshold_": self.mahalanobis_threshold_,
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
        obj.temperature_ = float(payload.get("temperature_", 1.0))
        obj.calibration_metrics_ = dict(payload.get("calibration_metrics_") or {})
        obj.cluster_means_ = {str(k): np.asarray(v, dtype=float) for k, v in (payload.get("cluster_means_") or {}).items()}
        obj.cluster_inv_covs_ = {str(k): np.asarray(v, dtype=float) for k, v in (payload.get("cluster_inv_covs_") or {}).items()}
        obj.mahalanobis_threshold_ = float(payload.get("mahalanobis_threshold_", 7.5))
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
