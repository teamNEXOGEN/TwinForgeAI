"""Learned causal RUL & calibrated horizon-risk forecaster using CQR intervals."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor

from .calibration import RiskCalibrator


def _fast_slope(arr: np.ndarray, sample_seconds: float) -> float:
    """Compute fast causal OLS/robust slope in units per hour over a 1D array."""
    n = len(arr)
    if n < 2:
        return 0.0
    # Subsample evenly up to 60 points for speed and noise damping
    step = max(1, n // 60)
    sub = arr[::step]
    m = len(sub)
    if m < 2:
        return 0.0
    x = np.arange(m, dtype=float) * (step * float(sample_seconds) / 3600.0)
    xm = float(x.mean())
    ym = float(sub.mean())
    dx = x - xm
    denom = float(np.dot(dx, dx))
    if denom <= 1e-12:
        return 0.0
    return float(np.dot(dx, sub - ym) / denom)


def extract_rul_features(
    y_series: Sequence[float] | np.ndarray,
    sample_seconds: float = 60.0,
) -> np.ndarray:
    """Extract strictly causal trailing degradation-index features at the current timestep."""
    arr = np.asarray(y_series, dtype=float)
    arr = arr[~np.isnan(arr)]
    if len(arr) == 0:
        return np.zeros(18, dtype=float)

    n = len(arr)
    sp_h = 3600.0 / max(float(sample_seconds), 1.0)
    w1 = max(2, int(round(1.0 * sp_h)))
    w2 = max(2, int(round(2.0 * sp_h)))
    w4 = max(2, int(round(4.0 * sp_h)))
    w8 = max(2, int(round(8.0 * sp_h)))
    w12 = max(2, int(round(12.0 * sp_h)))
    w24 = max(2, int(round(24.0 * sp_h)))

    y_now = float(arr[-1])
    y_max = float(np.max(arr[-w24:]))
    y_mean_2h = float(np.mean(arr[-w2:]))
    y_mean_4h = float(np.mean(arr[-w4:]))
    y_mean_8h = float(np.mean(arr[-w8:]))

    s1 = _fast_slope(arr[-w1:], sample_seconds)
    s2 = _fast_slope(arr[-w2:], sample_seconds)
    s4 = _fast_slope(arr[-w4:], sample_seconds)
    s8 = _fast_slope(arr[-w8:], sample_seconds)
    s12 = _fast_slope(arr[-w12:], sample_seconds)

    accel_2v8 = s2 - s8
    accel_4v12 = s4 - s12
    rel_rate = s4 / max(y_now, 0.05)

    # Elapsed hours since crossing early onset thresholds (strictly causal in buffer)
    above_005 = np.flatnonzero(arr >= 0.05)
    above_010 = np.flatnonzero(arr >= 0.10)
    elapsed_005_h = (n - 1 - int(above_005[0])) / sp_h if len(above_005) else 0.0
    elapsed_010_h = (n - 1 - int(above_010[0])) / sp_h if len(above_010) else 0.0

    # Volatility around recent linear trend (smoothness indicator)
    tail4 = arr[-min(n, w4):]
    if len(tail4) >= 4:
        x_t = np.arange(len(tail4), dtype=float) / sp_h
        resid_std = float(np.std(tail4 - (tail4[0] + s4 * x_t)))
    else:
        resid_std = 0.0

    eff_slope = max(s4, s8 * 0.8 + s2 * 0.2, 1e-4)
    lin_rul_10 = max(0.0, 1.0 - y_now) / eff_slope
    lin_rul_115 = max(0.0, 1.15 - y_now) / eff_slope

    return np.asarray(
        [
            y_now,
            y_max,
            y_mean_2h,
            y_mean_4h,
            y_mean_8h,
            s1,
            s2,
            s4,
            s8,
            s12,
            accel_2v8,
            accel_4v12,
            rel_rate,
            elapsed_005_h,
            elapsed_010_h,
            resid_std,
            min(lin_rul_10, 150.0),
            min(lin_rul_115, 150.0),
        ],
        dtype=float,
    )


class RULForecaster:
    """Conformalized Quantile Regression (CQR) + calibrated horizon-risk RUL predictor."""

    def __init__(self, confidence: float = 0.90, horizon_h: float = 24.0, random_state: int = 42):
        self.confidence = float(confidence)
        self.horizon_h = float(horizon_h)
        self.random_state = int(random_state)

        common = dict(
            max_iter=200,
            max_depth=5,
            learning_rate=0.06,
            min_samples_leaf=25,
            random_state=self.random_state,
        )
        self.model_med = HistGradientBoostingRegressor(loss="quantile", quantile=0.50, **common)
        self.model_low = HistGradientBoostingRegressor(loss="quantile", quantile=0.05, **common)
        self.model_high = HistGradientBoostingRegressor(loss="quantile", quantile=0.95, **common)
        self.risk_clf = HistGradientBoostingClassifier(
            max_iter=150,
            max_depth=4,
            learning_rate=0.06,
            min_samples_leaf=25,
            random_state=self.random_state,
        )
        self.risk_calibrator = RiskCalibrator(method="isotonic")
        self.cqr_scale: float = 1.0
        self.is_fitted = False

    def fit(
        self,
        X_train: np.ndarray,
        y_rul_train: np.ndarray,
        X_val: np.ndarray | None = None,
        y_rul_val: np.ndarray | None = None,
    ) -> RULForecaster:
        """Fit quantile RUL models on training runs and calibrate CQR + risk on validation runs."""
        X_tr = np.asarray(X_train, dtype=float)
        y_tr = np.maximum(0.0, np.asarray(y_rul_train, dtype=float))

        self.model_med.fit(X_tr, y_tr)
        self.model_low.fit(X_tr, y_tr)
        self.model_high.fit(X_tr, y_tr)

        # Fit base risk classifier on training horizon labels (RUL <= horizon_h)
        y_bin_tr = (y_tr <= self.horizon_h).astype(int)
        self.risk_clf.fit(self._risk_features(X_tr), y_bin_tr)

        # Calibrate CQR interval multiplier & isotonic risk strictly on validation runs
        X_cal = np.asarray(X_val, dtype=float) if X_val is not None else X_tr
        y_cal = np.maximum(0.0, np.asarray(y_rul_val, dtype=float)) if y_rul_val is not None else y_tr

        q_lo = np.maximum(0.0, self.model_low.predict(X_cal))
        q_med = np.maximum(0.0, self.model_med.predict(X_cal))
        q_hi = np.maximum(q_med, self.model_high.predict(X_cal))
        q_lo = np.minimum(q_lo, q_med)

        scale_denom = np.maximum.reduce([q_hi - q_lo, 0.15 * q_med, np.full_like(q_med, 1.0)])
        nonconf = np.maximum(q_lo - y_cal, y_cal - q_hi) / scale_denom
        n = len(nonconf)
        level = min(0.99, self.confidence * (1.0 + 1.0 / max(n, 1)))
        self.cqr_scale = float(max(0.0, np.quantile(nonconf, level)))

        raw_risk_val = self.risk_clf.predict_proba(self._risk_features(X_cal))[:, 1]
        y_bin_cal = (y_cal <= self.horizon_h).astype(int)
        if len(np.unique(y_bin_cal)) >= 2:
            self.risk_calibrator.fit(raw_risk_val, y_bin_cal)
        else:
            # Fallback fit if validation has single class
            raw_risk_tr = self.risk_clf.predict_proba(self._risk_features(X_tr))[:, 1]
            self.risk_calibrator.fit(raw_risk_tr, y_bin_tr)

        self.is_fitted = True
        return self

    def _risk_features(self, X: np.ndarray) -> np.ndarray:
        """Augment base features with quantile RUL predictions for horizon risk estimation."""
        q_med = np.maximum(0.0, self.model_med.predict(X))
        q_lo = np.maximum(0.0, np.minimum(q_med, self.model_low.predict(X)))
        q_hi = np.maximum(q_med, self.model_high.predict(X))
        return np.hstack([X, q_med.reshape(-1, 1), q_lo.reshape(-1, 1), q_hi.reshape(-1, 1)])

    def predict(
        self,
        y_series: Sequence[float] | np.ndarray,
        sample_seconds: float = 60.0,
    ) -> dict[str, float]:
        """Predict RUL point estimate, conformalized interval, and calibrated horizon risk."""
        if not self.is_fitted:
            raise RuntimeError("RULForecaster must be fitted before predict()")

        feats = extract_rul_features(y_series, sample_seconds=sample_seconds).reshape(1, -1)
        q_med = float(max(0.0, self.model_med.predict(feats)[0]))
        q_lo = float(max(0.0, min(q_med, self.model_low.predict(feats)[0])))
        q_hi = float(max(q_med, self.model_high.predict(feats)[0]))

        scale_denom = max(q_hi - q_lo, 0.15 * q_med, 1.0)
        pad = self.cqr_scale * scale_denom
        rul_low = float(max(0.0, q_lo - pad))
        rul_high = float(max(q_med, q_hi + pad))

        raw_risk = float(self.risk_clf.predict_proba(self._risk_features(feats))[0, 1])
        risk = float(self.risk_calibrator.calibrate(raw_risk))
        risk = float(np.clip(risk, 0.0, 1.0))

        # Monotonic safeguard: if current index already exceeded failure threshold, clamp to 0 / 1.0
        y_now = float(feats[0, 0])
        if y_now >= 1.25:
            q_med = 0.0
            rul_low = 0.0
            risk = 1.0

        return {
            "rul_h": round(q_med, 4),
            "rul_low_h": round(min(rul_low, q_med), 4),
            "rul_high_h": round(max(q_med, rul_high), 4),
            "risk_in_horizon": round(risk, 4),
        }

    def save(self, model_dir: str | Path) -> Path:
        """Persist fitted CQR forecaster and calibrator to disk."""
        out_path = Path(model_dir) / "rul_forecaster.joblib"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "confidence": self.confidence,
                "horizon_h": self.horizon_h,
                "random_state": self.random_state,
                "model_med": self.model_med,
                "model_low": self.model_low,
                "model_high": self.model_high,
                "risk_clf": self.risk_clf,
                "risk_calibrator": self.risk_calibrator,
                "cqr_scale": self.cqr_scale,
            },
            out_path,
        )
        return out_path

    @classmethod
    def load(cls, model_dir: str | Path) -> RULForecaster | None:
        """Reload persisted RULForecaster if present, else return None."""
        path = Path(model_dir) / "rul_forecaster.joblib"
        if not path.exists():
            return None
        payload = joblib.load(path)
        obj = cls(
            confidence=float(payload["confidence"]),
            horizon_h=float(payload["horizon_h"]),
            random_state=int(payload["random_state"]),
        )
        obj.model_med = payload["model_med"]
        obj.model_low = payload["model_low"]
        obj.model_high = payload["model_high"]
        obj.risk_clf = payload["risk_clf"]
        obj.risk_calibrator = payload["risk_calibrator"]
        obj.cqr_scale = float(payload["cqr_scale"])
        obj.is_fitted = True
        return obj
