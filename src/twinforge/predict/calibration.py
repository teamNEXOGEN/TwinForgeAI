"""Risk probability calibration fitted strictly on validation runs (PS 7.3, 10.22)."""

from __future__ import annotations

from collections.abc import Sequence
import math
from typing import Any

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression


class RiskCalibrator:
    """Calibrate heuristic risk scores against observed failure outcomes.

    Must be fitted only on held-out validation runs, never on test runs.
    """

    def __init__(self, method: str = "isotonic"):
        if method not in ("isotonic", "platt"):
            raise ValueError("method must be 'isotonic' or 'platt'")
        self.method = method
        self._model: Any = None
        self.is_fitted = False

    def fit(
        self,
        raw_risk: Sequence[float] | np.ndarray,
        outcomes: Sequence[Any] | np.ndarray,
    ) -> RiskCalibrator:
        """Fit calibration mapping from raw risk scores in [0, 1] to binary outcomes."""
        x = np.clip(np.asarray(raw_risk, dtype=float), 1e-6, 1.0 - 1e-6)
        y = np.asarray(outcomes, dtype=int)
        if x.ndim != 1 or y.ndim != 1 or len(x) != len(y) or len(x) < 2:
            raise ValueError("raw_risk and outcomes must be 1D sequences of equal length >= 2")
        if len(np.unique(y)) < 2 and self.method == "platt":
            raise ValueError("Platt scaling requires both positive and negative outcomes")

        if self.method == "isotonic":
            model = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
            model.fit(x, y)
            self._model = model
        else:
            logits = np.log(x / (1.0 - x)).reshape(-1, 1)
            model = LogisticRegression()
            model.fit(logits, y)
            self._model = model

        self.is_fitted = True
        return self

    def calibrate(self, raw_risk: Sequence[float] | np.ndarray | float) -> np.ndarray | float:
        """Transform raw risk scores into calibrated probabilities in [0, 1]."""
        if not self.is_fitted:
            raise RuntimeError("RiskCalibrator must be fitted before calling calibrate()")

        scalar_input = np.isscalar(raw_risk)
        arr = np.atleast_1d(np.asarray(raw_risk, dtype=float))
        clipped = np.clip(arr, 1e-6, 1.0 - 1e-6)

        if self.method == "isotonic":
            out = np.asarray(self._model.predict(clipped), dtype=float)
        else:
            logits = np.log(clipped / (1.0 - clipped)).reshape(-1, 1)
            out = np.asarray(self._model.predict_proba(logits)[:, 1], dtype=float)

        out = np.clip(out, 0.0, 1.0)
        return float(out[0]) if scalar_input else out


class ConformalRiskCalibrator:
    """Per-component Inductive Venn-ABERS + regularized Platt conformal risk calibrator.

    Calibrates P(RUL <= horizon_h) strictly on validation runs using component-stratified
    Venn-ABERS isotonic multi-probability predictions blended with smooth regularized
    logistic scaling on horizon margin (horizon_h - pred_rul), shrunk hierarchically
    toward global calibration for small-sample components.
    """

    method: str = "conformal"

    def __init__(self, shrinkage_k: float = 35.0, min_comp_samples: int = 10, va_weight: float = 0.60):
        self.shrinkage_k = float(shrinkage_k)
        self.min_comp_samples = int(min_comp_samples)
        self.va_weight = float(va_weight)
        self.horizon_h: float = 24.0
        self.global_model_: dict[str, Any] = {}
        self.comp_models_: dict[int, dict[str, Any]] = {}
        self.is_fitted: bool = False

    @staticmethod
    def _fit_single(scores: np.ndarray, labels: np.ndarray) -> dict[str, Any] | None:
        if len(scores) < 5 or len(np.unique(labels)) < 2:
            return None
        lo = float(np.min(scores)) - 1.0
        hi = float(np.max(scores)) + 1.0
        if hi <= lo + 1e-6:
            return None
        grid = np.linspace(lo, hi, 81)
        p0_arr = np.empty_like(grid)
        p1_arr = np.empty_like(grid)
        pva_arr = np.empty_like(grid)
        for gi, s in enumerate(grid):
            sx = np.append(scores, float(s))
            p0 = float(
                IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
                .fit(sx, np.append(labels, 0))
                .predict([float(s)])[0]
            )
            p1 = float(
                IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
                .fit(sx, np.append(labels, 1))
                .predict([float(s)])[0]
            )
            p0_arr[gi] = p0
            p1_arr[gi] = p1
            pva_arr[gi] = p1 / max(1.0 - p0 + p1, 1e-9)

        lr = LogisticRegression(C=1.0).fit(scores.reshape(-1, 1), labels)
        return {
            "grid": grid,
            "p0": p0_arr,
            "p1": p1_arr,
            "pva": pva_arr,
            "coef": float(lr.coef_[0, 0]),
            "intercept": float(lr.intercept_[0]),
            "n": int(len(scores)),
        }

    def _eval_single(self, model: dict[str, Any], scores: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        pva = np.interp(scores, model["grid"], model["pva"])
        p0 = np.interp(scores, model["grid"], model["p0"])
        p1 = np.interp(scores, model["grid"], model["p1"])
        logits = np.clip(model["coef"] * scores + model["intercept"], -30.0, 30.0)
        plr = 1.0 / (1.0 + np.exp(-logits))
        pmid = np.clip(self.va_weight * pva + (1.0 - self.va_weight) * plr, 0.0, 1.0)
        return pmid, np.clip(p0, 0.0, 1.0), np.clip(p1, 0.0, 1.0)

    def fit(
        self,
        pred_rul: Sequence[float] | np.ndarray,
        scale: Sequence[float] | np.ndarray,
        true_rul: Sequence[float] | np.ndarray,
        horizon_h: float = 24.0,
        component_ids: Sequence[int] | np.ndarray | None = None,
    ) -> ConformalRiskCalibrator:
        """Fit per-component and global Venn-ABERS conformal risk models on validation data."""
        pred = np.asarray(pred_rul, dtype=float)
        sc = np.maximum(np.asarray(scale, dtype=float), 1e-3)
        y = np.asarray(true_rul, dtype=float)
        if not (pred.shape == sc.shape == y.shape) or pred.ndim != 1 or len(pred) < 5:
            raise ValueError("pred_rul, scale, and true_rul must be 1D arrays of equal length >= 5")

        self.horizon_h = float(horizon_h)
        margin = self.horizon_h - pred
        labels = (y <= self.horizon_h).astype(int)

        glob = self._fit_single(margin, labels)
        if glob is None:
            # Fallback when validation lacks both positive and negative binary labels
            rate = float(np.mean(labels))
            grid = np.array([-30.0, 30.0], dtype=float)
            self.global_model_ = {
                "grid": grid,
                "p0": np.array([max(0.0, rate - 0.05), min(1.0, rate + 0.05)]),
                "p1": np.array([max(0.0, rate - 0.05), min(1.0, rate + 0.05)]),
                "pva": np.array([rate, rate]),
                "coef": 0.15,
                "intercept": 0.0,
                "n": int(len(labels)),
            }
        else:
            self.global_model_ = glob

        self.comp_models_ = {}
        if component_ids is not None:
            cids = np.rint(np.asarray(component_ids, dtype=float)).astype(int)
            for cid in np.unique(cids):
                if cid < 0:
                    continue
                mask = cids == cid
                if int(np.sum(mask)) >= self.min_comp_samples:
                    cm = self._fit_single(margin[mask], labels[mask])
                    if cm is not None:
                        self.comp_models_[int(cid)] = cm

        self.is_fitted = True
        return self

    def calibrate_probs(
        self,
        pred_rul: Sequence[float] | np.ndarray | float,
        scale: Sequence[float] | np.ndarray | float,
        horizon_h: float | None = None,
        component_ids: Sequence[int] | np.ndarray | int | None = None,
    ) -> np.ndarray | float:
        """Estimate calibrated P(RUL <= horizon_h) per component via conformal Venn-ABERS."""
        if not self.is_fitted:
            raise RuntimeError("ConformalRiskCalibrator must be fitted before calibrate_probs()")

        scalar = np.isscalar(pred_rul)
        p_arr = np.atleast_1d(np.asarray(pred_rul, dtype=float))
        h_eff = self.horizon_h if horizon_h is None else float(horizon_h)
        margin = h_eff - p_arr

        p_glob, _, _ = self._eval_single(self.global_model_, margin)
        if component_ids is None:
            out = p_glob
        else:
            cids = np.atleast_1d(np.rint(np.asarray(component_ids, dtype=float)).astype(int))
            if len(cids) == 1 and len(p_arr) > 1:
                cids = np.full(len(p_arr), cids[0], dtype=int)
            out = np.empty_like(p_glob)
            for idx in range(len(p_arr)):
                cid = int(cids[idx])
                cm = self.comp_models_.get(cid)
                if cm is None:
                    out[idx] = p_glob[idx]
                else:
                    n_c = float(cm["n"])
                    w_c = n_c / (n_c + self.shrinkage_k)
                    p_c, _, _ = self._eval_single(cm, np.array([margin[idx]]))
                    out[idx] = w_c * float(p_c[0]) + (1.0 - w_c) * float(p_glob[idx])

        out = np.clip(out, 0.0, 1.0)
        return float(out[0]) if scalar else out

    def predict_interval(
        self,
        pred_rul: float,
        scale: float,
        horizon_h: float | None = None,
        component_id: int = -1,
    ) -> tuple[float, float, float]:
        """Return (p_mid, p_lo, p_hi) Venn-ABERS multi-probability conformal bounds."""
        h_eff = self.horizon_h if horizon_h is None else float(horizon_h)
        margin = np.array([h_eff - float(pred_rul)], dtype=float)
        pg, g0, g1 = self._eval_single(self.global_model_, margin)
        cm = self.comp_models_.get(int(component_id))
        if cm is None:
            return float(pg[0]), float(g0[0]), float(g1[0])
        w_c = float(cm["n"]) / (float(cm["n"]) + self.shrinkage_k)
        pc, c0, c1 = self._eval_single(cm, margin)
        return (
            float(np.clip(w_c * pc[0] + (1.0 - w_c) * pg[0], 0.0, 1.0)),
            float(np.clip(w_c * c0[0] + (1.0 - w_c) * g0[0], 0.0, 1.0)),
            float(np.clip(w_c * c1[0] + (1.0 - w_c) * g1[0], 0.0, 1.0)),
        )

    # Compatibility shim matching RiskCalibrator signature
    def calibrate(self, raw_risk: Sequence[float] | np.ndarray | float) -> np.ndarray | float:
        """Pass-through clamp for compatibility when raw calibrated risk is provided."""
        return np.clip(raw_risk, 0.0, 1.0) if not np.isscalar(raw_risk) else float(np.clip(float(raw_risk), 0.0, 1.0))
