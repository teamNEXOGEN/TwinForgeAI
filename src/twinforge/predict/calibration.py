"""Risk probability calibration fitted strictly on validation runs (PS 7.3, 10.22)."""

from __future__ import annotations

from collections.abc import Sequence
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
