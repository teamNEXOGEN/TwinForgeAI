"""Learned causal RUL & calibrated horizon-risk forecaster using CQR intervals."""

from __future__ import annotations

from collections.abc import Sequence
import math
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

from ..utils.model_io import safe_joblib_load
from .calibration import RiskCalibrator


PUMP_COMPONENT_INDEX: dict[str, int] = {
    "motor": 0,
    "coupling": 1,
    "shaft": 2,
    "bearing": 3,
    "impeller": 4,
    "volute_casing": 5,
    "wear_rings": 6,
    "mechanical_seal": 7,
    "suction_line": 8,
}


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
    component: str | None = None,
) -> np.ndarray:
    """Extract strictly causal trailing degradation-index features at the current timestep."""
    arr = np.asarray(y_series, dtype=float)
    arr = arr[~np.isnan(arr)]
    comp_id = float(PUMP_COMPONENT_INDEX.get(str(component), -1)) if component else -1.0
    if len(arr) == 0:
        return np.zeros(22, dtype=float)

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
    y_2h_ago = float(arr[-min(n, w2)])
    y_4h_ago = float(arr[-min(n, w4)])
    y_8h_ago = float(arr[-min(n, w8)])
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

    above_005 = np.flatnonzero(arr >= 0.05)
    above_010 = np.flatnonzero(arr >= 0.10)
    elapsed_005_h = (n - 1 - int(above_005[0])) / sp_h if len(above_005) else 0.0
    elapsed_010_h = (n - 1 - int(above_010[0])) / sp_h if len(above_010) else 0.0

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
            y_2h_ago,
            y_4h_ago,
            y_8h_ago,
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
            comp_id,
        ],
        dtype=float,
    )


def _normal_cdf(z: np.ndarray) -> np.ndarray:
    """Vectorized standard normal CDF using math.erf."""
    return np.asarray([0.5 * (1.0 + math.erf(float(v) / math.sqrt(2.0))) for v in z], dtype=float)


class RULForecaster:
    """Conformalized Quantile Regression (CQR) + calibrated horizon-risk RUL predictor."""

    def __init__(self, confidence: float = 0.90, horizon_h: float = 24.0, random_state: int = 42):
        self.confidence = float(confidence)
        self.horizon_h = float(horizon_h)
        self.random_state = int(random_state)

        common = dict(
            max_iter=250,
            max_depth=6,
            learning_rate=0.05,
            min_samples_leaf=20,
            random_state=self.random_state,
        )
        self.model_med = HistGradientBoostingRegressor(loss="quantile", quantile=0.50, **common)
        self.model_p25 = HistGradientBoostingRegressor(loss="quantile", quantile=0.25, **common)
        self.model_low = HistGradientBoostingRegressor(loss="quantile", quantile=0.05, **common)
        self.model_high = HistGradientBoostingRegressor(loss="quantile", quantile=0.95, **common)
        self.risk_calibrator = RiskCalibrator(method="isotonic")
        self.cqr_scale: float = 1.0
        self.cqr_scale_by_comp: dict[int, float] = {}
        # Optional empirical prior from training degradation runs (not healthy asset lifetime).
        self.prior_rul_h: float | None = None
        self.is_fitted = False

    def _raw_horizon_prob(
        self,
        rul_med: np.ndarray,
        q_low: np.ndarray,
        q_high: np.ndarray,
    ) -> np.ndarray:
        """Compute uncalibrated P(RUL <= horizon_h) from predictive spread."""
        sigma_eff = np.maximum((q_high - q_low) / 3.29, 1.5)
        z = (self.horizon_h - rul_med) / sigma_eff
        return np.clip(_normal_cdf(z), 1e-4, 1.0 - 1e-4)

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
        self.model_p25.fit(X_tr, y_tr)
        self.model_low.fit(X_tr, y_tr)
        self.model_high.fit(X_tr, y_tr)

        X_cal = np.asarray(X_val, dtype=float) if X_val is not None else X_tr
        y_cal = np.maximum(0.0, np.asarray(y_rul_val, dtype=float)) if y_rul_val is not None else y_tr

        q_lo = np.maximum(0.0, self.model_low.predict(X_cal))
        q_med = np.maximum(0.0, self.model_med.predict(X_cal))
        q_hi = np.maximum(q_med, self.model_high.predict(X_cal))
        q_lo = np.minimum(q_lo, q_med)

        scale_denom = np.maximum.reduce([q_hi - q_lo, 0.15 * q_med, np.full_like(q_med, 2.5)])
        nonconf = np.maximum(q_lo - y_cal, y_cal - q_hi) / scale_denom
        n = len(nonconf)
        level = min(0.99, self.confidence * (1.0 + 1.0 / max(n, 1)))
        self.cqr_scale = float(max(0.0, np.quantile(nonconf, level)))
        self.prior_rul_h = round(float(np.median(y_tr)), 4) if len(y_tr) > 0 else None

        self.cqr_scale_by_comp = {}
        if X_cal.shape[1] >= 22:
            comp_ids = np.rint(X_cal[:, -1]).astype(int)
            # Time-series samples within each validation run are serially correlated,
            # so use a conservative effective sample quantile at the component level.
            lvl_c = min(0.995, self.confidence + (1.0 - self.confidence) * 0.45)
            for cid in np.unique(comp_ids):
                if cid < 0:
                    continue
                mask = comp_ids == cid
                nc_c = nonconf[mask]
                if len(nc_c) >= 10:
                    comp_q = float(max(0.0, np.quantile(nc_c, lvl_c)))
                    self.cqr_scale_by_comp[int(cid)] = max(self.cqr_scale, comp_q)

        pad = self.cqr_scale * scale_denom
        rul_lo = np.maximum(0.0, q_lo - pad)
        rul_hi = np.maximum(q_med, q_hi + pad)

        raw_risk_val = self._raw_horizon_prob(q_med, q_lo, q_hi)
        y_bin_cal = (y_cal <= self.horizon_h).astype(int)
        if len(np.unique(y_bin_cal)) >= 2:
            # Select between isotonic and Platt calibration using 3-fold stratified/strided validation Brier + ECE
            best_method = "isotonic"
            if len(raw_risk_val) >= 30:
                scores: dict[str, float] = {}
                for method in ("isotonic", "platt"):
                    try:
                        fold_preds = np.zeros_like(raw_risk_val)
                        for f in range(3):
                            val_mask = np.arange(len(raw_risk_val)) % 3 == f
                            tr_mask = ~val_mask
                            if len(np.unique(y_bin_cal[tr_mask])) < 2:
                                raise ValueError("single class fold")
                            cal_f = RiskCalibrator(method=method).fit(raw_risk_val[tr_mask], y_bin_cal[tr_mask])
                            fold_preds[val_mask] = cal_f.calibrate(raw_risk_val[val_mask])
                        brier_cv = float(np.mean((fold_preds - y_bin_cal) ** 2))
                        # 10-bin ECE
                        ece_cv = 0.0
                        bins = np.linspace(0.0, 1.0, 11)
                        for bi in range(10):
                            m = (fold_preds >= bins[bi]) & (fold_preds <= bins[bi + 1] if bi == 9 else fold_preds < bins[bi + 1])
                            if np.any(m):
                                ece_cv += (np.sum(m) / len(fold_preds)) * abs(float(np.mean(y_bin_cal[m])) - float(np.mean(fold_preds[m])))
                        scores[method] = brier_cv + ece_cv
                    except Exception:
                        pass
                if scores:
                    best_method = min(scores, key=lambda k: scores[k])
            self.risk_calibrator = RiskCalibrator(method=best_method).fit(raw_risk_val, y_bin_cal)
        else:
            q_lo_tr = np.maximum(0.0, self.model_low.predict(X_tr))
            q_med_tr = np.maximum(0.0, self.model_med.predict(X_tr))
            q_hi_tr = np.maximum(q_med_tr, self.model_high.predict(X_tr))
            raw_tr = self._raw_horizon_prob(q_med_tr, q_lo_tr, q_hi_tr)
            self.risk_calibrator.fit(raw_tr, (y_tr <= self.horizon_h).astype(int))

        self.is_fitted = True
        return self

    def predict(
        self,
        y_series: Sequence[float] | np.ndarray,
        sample_seconds: float = 60.0,
        component: str | None = None,
        min_index: float = 0.15,
        min_samples: int = 60,
    ) -> dict[str, Any]:
        """Predict RUL point estimate, conformalized interval, and calibrated horizon risk.

        When the series is healthy (below ``min_index``) or has insufficient/non-positive
        degradation slope, RUL quantiles are returned as ``None`` with ``reason`` set to
        ``'healthy'`` or ``'no_trend'`` rather than returning a default numeric RUL.
        """
        if not self.is_fitted:
            raise RuntimeError("RULForecaster must be fitted before predict()")

        arr = np.asarray(y_series, dtype=float)
        arr = arr[~np.isnan(arr)]
        y_now = float(arr[-1]) if len(arr) > 0 else 0.0
        if len(arr) == 0 or y_now < float(min_index):
            return {
                "status": "no_trend",
                "reason": "healthy",
                "rul_h": None,
                "rul_p25_h": None,
                "rul_low_h": None,
                "rul_high_h": None,
                "risk_in_horizon": 0.0
                if getattr(self.risk_calibrator, "is_fitted", False)
                else None,
                "prior_rul": getattr(self, "prior_rul_h", None),
            }

        slope_window = max(2, int(round(4.0 * 3600.0 / max(float(sample_seconds), 1.0))))
        slope = _fast_slope(arr[-min(len(arr), slope_window) :], sample_seconds)
        if len(arr) < int(min_samples) or slope <= 0.0:
            return {
                "status": "no_trend",
                "reason": "no_trend",
                "rul_h": None,
                "rul_p25_h": None,
                "rul_low_h": None,
                "rul_high_h": None,
                "risk_in_horizon": None,
                "prior_rul": getattr(self, "prior_rul_h", None),
            }

        feats = extract_rul_features(
            arr, sample_seconds=sample_seconds, component=component
        ).reshape(1, -1)
        q_med = float(max(0.0, self.model_med.predict(feats)[0]))
        q_lo = float(max(0.0, min(q_med, self.model_low.predict(feats)[0])))
        q_p25 = (
            float(max(q_lo, min(q_med, self.model_p25.predict(feats)[0])))
            if getattr(self, "model_p25", None) is not None
            else float(0.65 * q_med + 0.35 * q_lo)
        )
        q_hi = float(max(q_med, self.model_high.predict(feats)[0]))

        scale_denom = max(q_hi - q_lo, 0.15 * q_med, 2.5)
        comp_key = int(round(float(feats[0, -1]))) if feats.shape[1] >= 22 else -1
        cqr_scale = float(self.cqr_scale_by_comp.get(comp_key, self.cqr_scale))
        pad = cqr_scale * scale_denom
        rul_low = float(max(0.0, q_lo - pad))
        rul_high = float(max(q_med, q_hi + pad))

        raw_risk = float(
            self._raw_horizon_prob(
                np.array([q_med]), np.array([q_lo]), np.array([q_hi])
            )[0]
        )
        risk = float(self.risk_calibrator.calibrate(raw_risk))
        risk = float(np.clip(risk, 0.0, 1.0))

        if y_now >= 1.25:
            q_med = 0.0
            q_p25 = 0.0
            rul_low = 0.0
            risk = 1.0

        return {
            "status": "degrading",
            "reason": "degrading",
            "rul_h": round(q_med, 4),
            "rul_p25_h": round(min(q_p25, q_med), 4),
            "rul_low_h": round(min(rul_low, q_med), 4),
            "rul_high_h": round(max(q_med, rul_high), 4),
            "risk_in_horizon": round(risk, 4),
            "prior_rul": getattr(self, "prior_rul_h", None),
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
                "model_p25": self.model_p25,
                "model_low": self.model_low,
                "model_high": self.model_high,
                "risk_calibrator": self.risk_calibrator,
                "cqr_scale": self.cqr_scale,
                "cqr_scale_by_comp": self.cqr_scale_by_comp,
                "prior_rul_h": self.prior_rul_h,
            },
            out_path,
        )
        return out_path

    @classmethod
    def load(cls, model_dir: str | Path) -> RULForecaster | None:
        """Reload persisted RULForecaster if present and compatible, else return None."""
        payload = safe_joblib_load(Path(model_dir) / "rul_forecaster.joblib")
        if not isinstance(payload, dict) or "model_med" not in payload:
            return None
        obj = cls(
            confidence=float(payload["confidence"]),
            horizon_h=float(payload["horizon_h"]),
            random_state=int(payload["random_state"]),
        )
        obj.model_med = payload["model_med"]
        obj.model_p25 = payload.get("model_p25")
        obj.model_low = payload["model_low"]
        obj.model_high = payload["model_high"]
        obj.risk_calibrator = payload["risk_calibrator"]
        obj.cqr_scale = float(payload["cqr_scale"])
        obj.cqr_scale_by_comp = {int(k): float(v) for k, v in payload.get("cqr_scale_by_comp", {}).items()}
        obj.prior_rul_h = payload.get("prior_rul_h")
        obj.is_fitted = True
        return obj
