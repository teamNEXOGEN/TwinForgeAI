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
    """Per-component split-conformal predictive risk calibrator.

    Computes P(RUL <= horizon_h) using component-stratified signed conformal
    residuals u_i = (y_true_i - pred_i) / scale_i fitted strictly on validation runs,
    smoothed via piecewise-linear empirical conformal CDF with hierarchical shrinkage
    toward the global conformal residual distribution.
    """

    method: str = "conformal"

    def __init__(self, shrinkage_k: float = 25.0, min_comp_samples: int = 15):
        self.shrinkage_k = float(shrinkage_k)
        self.min_comp_samples = int(min_comp_samples)
        self.global_residuals_: np.ndarray = np.asarray([], dtype=float)
        self.comp_residuals_: dict[int, np.ndarray] = {}
        self.is_fitted: bool = False

    def fit(
        self,
        pred_rul: Sequence[float] | np.ndarray,
        scale: Sequence[float] | np.ndarray,
        true_rul: Sequence[float] | np.ndarray,
        component_ids: Sequence[int] | np.ndarray | None = None,
    ) -> ConformalRiskCalibrator:
        """Fit per-component and global conformal residual distributions on validation data."""
        pred = np.asarray(pred_rul, dtype=float)
        sc = np.maximum(np.asarray(scale, dtype=float), 1e-3)
        y = np.asarray(true_rul, dtype=float)
        if not (pred.shape == sc.shape == y.shape) or pred.ndim != 1 or len(pred) < 5:
            raise ValueError("pred_rul, scale, and true_rul must be 1D arrays of equal length >= 5")

        resid = np.sort((y - pred) / sc)
        self.global_residuals_ = resid
        self.comp_residuals_ = {}

        if component_ids is not None:
            cids = np.rint(np.asarray(component_ids, dtype=float)).astype(int)
            for cid in np.unique(cids):
                if cid < 0:
                    continue
                mask = cids == cid
                if int(np.sum(mask)) >= self.min_comp_samples:
                    self.comp_residuals_[int(cid)] = np.sort(((y[mask] - pred[mask]) / sc[mask]))

        self.is_fitted = True
        return self

    @staticmethod
    def _eval_conformal_cdf(z: np.ndarray, sorted_res: np.ndarray) -> np.ndarray:
        m = len(sorted_res)
        if m == 0:
            return np.clip(0.5 * (1.0 + np.tanh(z / 1.5)), 1e-4, 1.0 - 1e-4)
        # Piecewise-linear empirical quantiles mapped to finite-sample conformal p-values in [0.5/(m+1), (m+0.5)/(m+1)]
        probs = (np.arange(m, dtype=float) + 0.5) / float(m + 1)
        # Extend smoothly 1 scale unit beyond min/max validation residuals so tail calibration remains smooth
        lo_tail = float(sorted_res[0]) - max(1.0, 0.25 * float(np.std(sorted_res)))
        hi_tail = float(sorted_res[-1]) + max(1.0, 0.25 * float(np.std(sorted_res)))
        xp = np.concatenate(([lo_tail], sorted_res, [hi_tail]))
        fp = np.concatenate(([0.0], probs, [1.0]))
        return np.clip(np.interp(z, xp, fp), 0.0, 1.0)

    def calibrate_probs(
        self,
        pred_rul: Sequence[float] | np.ndarray | float,
        scale: Sequence[float] | np.ndarray | float,
        horizon_h: float = 24.0,
        component_ids: Sequence[int] | np.ndarray | int | None = None,
    ) -> np.ndarray | float:
        """Estimate calibrated P(RUL <= horizon_h) per component via conformal CDF."""
        if not self.is_fitted:
            raise RuntimeError("ConformalRiskCalibrator must be fitted before calibrate_probs()")

        scalar = np.isscalar(pred_rul)
        p_arr = np.atleast_1d(np.asarray(pred_rul, dtype=float))
        s_arr = np.maximum(np.atleast_1d(np.asarray(scale, dtype=float)), 1e-3)
        z = (float(horizon_h) - p_arr) / s_arr

        p_glob = self._eval_conformal_cdf(z, self.global_residuals_)
        if component_ids is None:
            out = p_glob
        else:
            cids = np.atleast_1d(np.rint(np.asarray(component_ids, dtype=float)).astype(int))
            if len(cids) == 1 and len(p_arr) > 1:
                cids = np.full(len(p_arr), cids[0], dtype=int)
            out = np.empty_like(p_glob)
            for idx in range(len(p_arr)):
                cid = int(cids[idx])
                comp_res = self.comp_residuals_.get(cid)
                if comp_res is None or len(comp_res) == 0:
                    out[idx] = p_glob[idx]
                else:
                    n_c = float(len(comp_res))
                    w_c = n_c / (n_c + self.shrinkage_k)
                    p_c = float(self._eval_conformal_cdf(np.array([z[idx]]), comp_res)[0])
                    out[idx] = w_c * p_c + (1.0 - w_c) * float(p_glob[idx])

        out = np.clip(out, 0.0, 1.0)
        return float(out[0]) if scalar else out

    def predict_interval(
        self,
        pred_rul: float,
        scale: float,
        horizon_h: float = 24.0,
        component_id: int = -1,
        alpha: float = 0.10,
    ) -> tuple[float, float, float]:
        """Return (p_mid, p_lo, p_hi) with finite-sample DKW probability bounds."""
        p_mid = float(
            self.calibrate_probs(pred_rul, scale, horizon_h=horizon_h, component_ids=int(component_id))
        )
        comp_res = self.comp_residuals_.get(int(component_id))
        n_ref = len(comp_res) if comp_res is not None else len(self.global_residuals_)
        # Conservative effective sample size accounting for autocorrelation (~1/4)
        n_eff = max(8.0, float(n_ref) / 4.0)
        eps = float(math.sqrt(math.log(2.0 / max(alpha, 1e-4)) / (2.0 * n_eff)))
        return p_mid, max(0.0, p_mid - eps), min(1.0, p_mid + eps)

    # Compatibility shim matching RiskCalibrator signature
    def calibrate(self, raw_risk: Sequence[float] | np.ndarray | float) -> np.ndarray | float:
        """Pass-through clamp for compatibility when raw calibrated risk is provided."""
        return np.clip(raw_risk, 0.0, 1.0) if not np.isscalar(raw_risk) else float(np.clip(float(raw_risk), 0.0, 1.0))
