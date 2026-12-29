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
from .calibration import ConformalRiskCalibrator, RiskCalibrator
from .envelope import (
    DEFAULT_TRAINING_ENVELOPE,
    DEFAULT_WIDENING_RULE,
    compute_index_roughness_and_reversals,
    compute_out_of_envelope_score,
    fit_validation_widening_rule,
    widening_multiplier,
)
from .state_space import KalmanDegradationFilter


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


def _pinball_loss(y_true: np.ndarray, y_pred: np.ndarray, quantile: float) -> float:
    err = y_true - y_pred
    return float(np.mean(np.maximum(quantile * err, (quantile - 1.0) * err)))


def extract_rul_features(
    y_series: Sequence[float] | np.ndarray,
    sample_seconds: float = 60.0,
    component: str | None = None,
    kf_state: dict[str, float] | None = None,
) -> np.ndarray:
    """Extract strictly causal trailing degradation-index + Kalman state features."""
    arr = np.asarray(y_series, dtype=float)
    arr = arr[~np.isnan(arr)]
    comp_id = float(PUMP_COMPONENT_INDEX.get(str(component), -1)) if component else -1.0
    if len(arr) == 0:
        out = np.zeros(27, dtype=float)
        out[-1] = comp_id
        return out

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

    if kf_state is None:
        kf_state = KalmanDegradationFilter().filter_last(arr, sample_seconds=sample_seconds)
    kf_level = float(kf_state["level"])
    kf_rate = float(kf_state["rate_per_h"])
    kf_lvl_std = float(kf_state["level_std"])
    kf_rate_std = float(kf_state["rate_std_per_h"])
    kf_rul_est = float(min(kf_state["kf_rul_est"], 150.0))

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
            kf_level,
            kf_rate,
            kf_lvl_std,
            kf_rate_std,
            kf_rul_est,
            comp_id,
        ],
        dtype=float,
    )


def _normal_cdf(z: np.ndarray) -> np.ndarray:
    """Vectorized standard normal CDF using math.erf."""
    return np.asarray([0.5 * (1.0 + math.erf(float(v) / math.sqrt(2.0))) for v in z], dtype=float)


class RULForecaster:
    """State-space Kalman + GBDT CQR ensemble with asymmetric loss & conformal risk calibration."""

    def __init__(
        self,
        confidence: float = 0.90,
        horizon_h: float = 24.0,
        random_state: int = 42,
        point_quantile: float = 0.38,
        use_kalman_ensemble: bool = True,
        use_bias_correction: bool = True,
        use_conformal_risk: bool = True,
    ):
        self.confidence = float(confidence)
        self.horizon_h = float(horizon_h)
        self.random_state = int(random_state)
        self.point_quantile = float(point_quantile)
        self.use_kalman_ensemble = bool(use_kalman_ensemble)
        self.use_bias_correction = bool(use_bias_correction)
        self.use_conformal_risk = bool(use_conformal_risk)

        common = dict(
            max_iter=250,
            max_depth=6,
            learning_rate=0.05,
            min_samples_leaf=20,
            random_state=self.random_state,
        )
        # Asymmetric pinball loss at point_quantile (< 0.50) penalizes optimistic late RUL errors more heavily.
        self.model_med = HistGradientBoostingRegressor(
            loss="quantile", quantile=self.point_quantile, **common
        )
        self.model_p20 = HistGradientBoostingRegressor(
            loss="quantile", quantile=0.20, **common
        )
        self.model_low = HistGradientBoostingRegressor(
            loss="quantile", quantile=0.05, **common
        )
        self.model_high = HistGradientBoostingRegressor(
            loss="quantile", quantile=0.95, **common
        )
        self.kf_filter = KalmanDegradationFilter()
        self.risk_calibrator: Any = (
            ConformalRiskCalibrator() if self.use_conformal_risk else RiskCalibrator(method="isotonic")
        )
        self.conformal_risk_calibrator = ConformalRiskCalibrator()
        self.cqr_scale: float = 1.0
        self.cqr_scale_by_comp: dict[int, float] = {}
        self.ensemble_kf_weight: float = 0.25 if self.use_kalman_ensemble else 0.0
        self.ensemble_kf_weight_by_comp: dict[int, float] = {}
        self.global_bias_correction_h: float = 0.0
        self.bias_correction_by_comp: dict[int, float] = {}
        # Optional empirical prior from training degradation runs (not healthy asset lifetime).
        self.prior_rul_h: float | None = None
        self.training_envelope: dict[str, Any] = dict(DEFAULT_TRAINING_ENVELOPE)
        self.widening_rule: dict[str, Any] = dict(DEFAULT_WIDENING_RULE)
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

    def _fit_kf_weight(
        self,
        q_gbdt: np.ndarray,
        q_kf: np.ndarray,
        y_true: np.ndarray,
    ) -> float:
        """Select convex weight w in [0.05, 0.50] blending Kalman filter and GBDT on validation data."""
        if not self.use_kalman_ensemble or len(y_true) < 5:
            return 0.0
        best_w = 0.20
        best_loss = float("inf")
        for w in (0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50):
            blend = (1.0 - w) * q_gbdt + w * np.clip(q_kf, 0.0, 150.0)
            loss = _pinball_loss(y_true, blend, self.point_quantile) + 0.25 * float(
                np.mean(np.abs(y_true - blend))
            )
            if loss < best_loss:
                best_loss = loss
                best_w = float(w)
        return best_w

    def fit(
        self,
        X_train: np.ndarray,
        y_rul_train: np.ndarray,
        X_val: np.ndarray | None = None,
        y_rul_val: np.ndarray | None = None,
        *,
        training_envelope: dict[str, Any] | None = None,
        X_val_stress: np.ndarray | None = None,
        y_val_stress: np.ndarray | None = None,
        val_env_scores: np.ndarray | None = None,
        val_reliability_scores: np.ndarray | None = None,
    ) -> RULForecaster:
        """Fit quantile RUL models on training runs and calibrate ensemble, bias, CQR, and risk on validation runs."""
        X_tr = np.asarray(X_train, dtype=float)
        y_tr = np.maximum(0.0, np.asarray(y_rul_train, dtype=float))

        self.model_med.fit(X_tr, y_tr)
        self.model_p20.fit(X_tr, y_tr)
        self.model_low.fit(X_tr, y_tr)
        self.model_high.fit(X_tr, y_tr)

        X_cal = np.asarray(X_val, dtype=float) if X_val is not None else X_tr
        y_cal = np.maximum(0.0, np.asarray(y_rul_val, dtype=float)) if y_rul_val is not None else y_tr

        q_lo_raw = np.maximum(0.0, self.model_low.predict(X_cal))
        q_gbdt = np.maximum(0.0, self.model_med.predict(X_cal))
        q_hi_raw = np.maximum(q_gbdt, self.model_high.predict(X_cal))
        q_lo_raw = np.minimum(q_lo_raw, q_gbdt)

        has_kf_feat = X_cal.shape[1] >= 27
        q_kf = np.clip(X_cal[:, -2], 0.0, 150.0) if has_kf_feat else q_gbdt
        comp_ids = (
            np.rint(X_cal[:, -1]).astype(int)
            if X_cal.shape[1] >= 22
            else np.full(len(y_cal), -1, dtype=int)
        )

        # 1. Fit state-space Kalman ensemble weights strictly on validation data
        self.ensemble_kf_weight = self._fit_kf_weight(q_gbdt, q_kf, y_cal) if has_kf_feat else 0.0
        self.ensemble_kf_weight_by_comp = {}
        ens_med = np.empty_like(q_gbdt)
        if self.use_kalman_ensemble and has_kf_feat:
            for idx_row in range(len(y_cal)):
                cid = int(comp_ids[idx_row])
                if cid >= 0 and cid not in self.ensemble_kf_weight_by_comp:
                    mask = comp_ids == cid
                    if int(np.sum(mask)) >= 10:
                        w_c = self._fit_kf_weight(q_gbdt[mask], q_kf[mask], y_cal[mask])
                        self.ensemble_kf_weight_by_comp[cid] = 0.65 * w_c + 0.35 * self.ensemble_kf_weight
                w = float(self.ensemble_kf_weight_by_comp.get(cid, self.ensemble_kf_weight))
                ens_med[idx_row] = (1.0 - w) * q_gbdt[idx_row] + w * q_kf[idx_row]
        else:
            ens_med[:] = q_gbdt

        # 2. Asymmetric validation bias correction so signed errors are not systematically optimistic
        self.global_bias_correction_h = 0.0
        self.bias_correction_by_comp = {}
        if self.use_bias_correction and len(y_cal) >= 5:
            err_glob = ens_med - y_cal
            # Target ~38% late-warning fraction on validation (62nd percentile of signed errors <= 0)
            self.global_bias_correction_h = float(
                np.clip(np.quantile(err_glob, 0.62), 0.0, 4.0)
            )
            for cid in np.unique(comp_ids):
                if cid < 0:
                    continue
                mask = comp_ids == cid
                if int(np.sum(mask)) >= 10:
                    err_c = ens_med[mask] - y_cal[mask]
                    shift_c = float(np.clip(np.quantile(err_c, 0.62), 0.0, 4.0))
                    # Smooth shrinkage toward global bias correction
                    self.bias_correction_by_comp[int(cid)] = round(
                        0.75 * shift_c + 0.25 * self.global_bias_correction_h, 4
                    )

        ens_corr = np.empty_like(ens_med)
        for idx_row in range(len(ens_med)):
            cid = int(comp_ids[idx_row])
            shift = float(
                self.bias_correction_by_comp.get(cid, self.global_bias_correction_h)
            )
            ens_corr[idx_row] = max(0.0, float(ens_med[idx_row]) - shift)

        q_lo = np.minimum(q_lo_raw, ens_corr)
        q_hi = np.maximum(q_hi_raw, ens_corr)

        # 3. CQR nonconformity intervals centered on final ensemble prediction
        scale_denom = np.maximum.reduce(
            [q_hi - q_lo, 0.15 * ens_corr, np.full_like(ens_corr, 2.5)]
        )
        nonconf = np.maximum(q_lo - y_cal, y_cal - q_hi) / scale_denom
        n = len(nonconf)
        level = min(0.99, self.confidence * (1.0 + 1.0 / max(n, 1)))
        self.cqr_scale = float(max(0.0, np.quantile(nonconf, level)))
        self.prior_rul_h = round(float(np.median(y_tr)), 4) if len(y_tr) > 0 else None

        self.cqr_scale_by_comp = {}
        lvl_c = min(0.995, self.confidence + (1.0 - self.confidence) * 0.45)
        for cid in np.unique(comp_ids):
            if cid < 0:
                continue
            mask = comp_ids == cid
            nc_c = nonconf[mask]
            if len(nc_c) >= 10:
                comp_q = float(max(0.0, np.quantile(nc_c, lvl_c)))
                self.cqr_scale_by_comp[int(cid)] = max(self.cqr_scale, comp_q)

        # 4. Per-component Venn-ABERS Conformal Risk Calibration (primary) + legacy global fallback calibrator
        cal_mask = y_cal > 0.0
        if int(np.sum(cal_mask)) < 10:
            cal_mask = np.ones(len(y_cal), dtype=bool)
        scale_eff = np.maximum.reduce(
            [(q_hi - q_lo) / 3.29, 0.10 * ens_corr, np.full_like(ens_corr, 1.5)]
        )
        self.conformal_risk_calibrator = ConformalRiskCalibrator(
            shrinkage_k=35.0, min_comp_samples=10
        ).fit(
            ens_corr[cal_mask],
            scale_eff[cal_mask],
            y_cal[cal_mask],
            horizon_h=self.horizon_h,
            component_ids=comp_ids[cal_mask],
        )

        if self.use_conformal_risk:
            self.risk_calibrator = self.conformal_risk_calibrator
        else:
            raw_risk_val = self._raw_horizon_prob(ens_corr, q_lo, q_hi)
            y_bin_cal = (y_cal <= self.horizon_h).astype(int)
            if len(np.unique(y_bin_cal)) >= 2:
                self.risk_calibrator = RiskCalibrator(method="isotonic").fit(raw_risk_val, y_bin_cal)
            else:
                q_lo_tr = np.maximum(0.0, self.model_low.predict(X_tr))
                q_med_tr = np.maximum(0.0, self.model_med.predict(X_tr))
                q_hi_tr = np.maximum(q_med_tr, self.model_high.predict(X_tr))
                raw_tr = self._raw_horizon_prob(q_med_tr, q_lo_tr, q_hi_tr)
                self.risk_calibrator = RiskCalibrator(method="isotonic").fit(
                    raw_tr, (y_tr <= self.horizon_h).astype(int)
                )

        # 5. Record empirical training envelope bounds & fit widening rule strictly on validation data
        train_max_h = float(np.quantile(y_tr, 0.99)) if len(y_tr) >= 10 else float(DEFAULT_TRAINING_ENVELOPE["train_max_horizon_h"])
        train_idx_noise = (
            float(np.median(X_tr[:, 18]))
            if X_tr.shape[1] >= 19 and len(X_tr) >= 5 and float(np.median(X_tr[:, 18])) > 1e-4
            else float(DEFAULT_TRAINING_ENVELOPE["train_index_noise_ref"])
        )
        env_base = dict(DEFAULT_TRAINING_ENVELOPE)
        if training_envelope:
            env_base.update(training_envelope)
        env_base["train_max_horizon_h"] = round(max(12.0, train_max_h), 2)
        env_base["train_index_noise_ref"] = round(train_idx_noise, 5)
        self.training_envelope = env_base

        X_env = np.asarray(X_val_stress, dtype=float) if X_val_stress is not None else X_cal
        y_env = np.maximum(0.0, np.asarray(y_val_stress, dtype=float)) if y_val_stress is not None else y_cal
        if X_env is not None and len(X_env) >= 15:
            ev_lo = np.maximum(0.0, self.model_low.predict(X_env))
            ev_gbdt = np.maximum(0.0, self.model_med.predict(X_env))
            ev_hi = np.maximum(ev_gbdt, self.model_high.predict(X_env))
            ev_cids = np.rint(X_env[:, -1]).astype(int) if X_env.shape[1] >= 22 else np.full(len(y_env), -1, dtype=int)
            ev_kf = np.clip(X_env[:, -2], 0.0, 150.0) if X_env.shape[1] >= 27 else ev_gbdt
            ev_ens = np.empty_like(ev_gbdt)
            for idx_row in range(len(y_env)):
                cid = int(ev_cids[idx_row])
                w = float(self.ensemble_kf_weight_by_comp.get(cid, self.ensemble_kf_weight)) if self.use_kalman_ensemble else 0.0
                shift = float(self.bias_correction_by_comp.get(cid, self.global_bias_correction_h)) if self.use_bias_correction else 0.0
                ev_ens[idx_row] = max(0.0, ((1.0 - w) * ev_gbdt[idx_row] + w * ev_kf[idx_row]) - shift)
            ev_lo = np.minimum(ev_lo, ev_ens)
            ev_hi = np.maximum(ev_hi, ev_ens)
            ev_denom = np.maximum.reduce([ev_hi - ev_lo, 0.15 * ev_ens, np.full_like(ev_ens, 2.5)])
            ev_pad = np.array([
                max(0.5, float(self.cqr_scale_by_comp.get(int(ev_cids[i]), self.cqr_scale)) * float(ev_denom[i]))
                for i in range(len(y_env))
            ])
            miss_dist = np.maximum(0.0, np.maximum(ev_lo - y_env, y_env - ev_hi))
            req_mults = np.maximum(1.0, miss_dist / ev_pad)
            rel_errs = np.abs(ev_ens - y_env) / np.maximum(y_env, 4.0)
            if val_env_scores is not None and len(val_env_scores) == len(y_env):
                scores_for_rule = np.asarray(val_env_scores, dtype=float)
                rels_for_rule = (
                    np.asarray(val_reliability_scores, dtype=float)
                    if val_reliability_scores is not None and len(val_reliability_scores) == len(y_env)
                    else scores_for_rule
                )
            else:
                # Derive endogenous validation out-of-envelope scores from feature matrix
                scores_for_rule = np.array([
                    compute_out_of_envelope_score(
                        resid_std=float(X_env[i, 18]) if X_env.shape[1] >= 19 else None,
                        rate_per_h=float(X_env[i, 10]) if X_env.shape[1] >= 11 else None,
                        kf_rate_std=float(X_env[i, 24]) if X_env.shape[1] >= 25 else None,
                        horizon_est_h=float(X_env[i, 19]) if X_env.shape[1] >= 20 else None,
                        training_envelope=self.training_envelope,
                    )["score"]
                    for i in range(len(y_env))
                ])
                rels_for_rule = scores_for_rule
            self.widening_rule = fit_validation_widening_rule(
                scores_for_rule,
                req_mults,
                confidence=self.confidence,
                rel_errors=rel_errs,
                reliability_scores=rels_for_rule,
            )

        self.is_fitted = True
        return self

    def predict(
        self,
        y_series: Sequence[float] | np.ndarray,
        sample_seconds: float = 60.0,
        component: str | None = None,
        min_index: float = 0.15,
        min_samples: int = 60,
        context_info: dict[str, Any] | None = None,
        apply_envelope_guard: bool = True,
    ) -> dict[str, Any]:
        """Predict ensembled RUL, P20 decision RUL, CQR range, and out-of-envelope reliability.

        Computes an out-of-envelope score across load, ambient, residual noise, and horizon:
        - Healthy or non-positive slope: returns ``None`` with ``reason`` 'healthy' or 'no_trend'.
        - Long horizon beyond training range: returns ``rul_display_mode`` 'lower_bound' (with
          ``rul_low_h`` and ``rul_high_h = None``) or 'trend' instead of a clamped point estimate.
        - High out-of-envelope score: widens intervals using the validation-fitted widening rule,
          or withholds point + interval with ``reason = 'not_reliable'`` ("RUL not reliable").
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
                "rul_display_mode": "no_trend",
                "rul_reliable": True,
                "rul_h": None,
                "rul_p20_h": None,
                "rul_p25_h": None,
                "rul_low_h": None,
                "rul_high_h": None,
                "risk_in_horizon": 0.0
                if getattr(self.risk_calibrator, "is_fitted", False)
                else None,
                "out_of_envelope_score": 0.0,
                "widening_factor": 1.0,
                "prior_rul": getattr(self, "prior_rul_h", None),
            }

        slope_window = max(2, int(round(4.0 * 3600.0 / max(float(sample_seconds), 1.0))))
        slope = _fast_slope(arr[-min(len(arr), slope_window) :], sample_seconds)
        if len(arr) < int(min_samples) or slope <= 0.0:
            return {
                "status": "no_trend",
                "reason": "no_trend",
                "rul_display_mode": "no_trend",
                "rul_reliable": True,
                "rul_h": None,
                "rul_p20_h": None,
                "rul_p25_h": None,
                "rul_low_h": None,
                "rul_high_h": None,
                "risk_in_horizon": None,
                "out_of_envelope_score": 0.0,
                "widening_factor": 1.0,
                "prior_rul": getattr(self, "prior_rul_h", None),
            }

        kf_pred = self.kf_filter.predict_rul(
            arr,
            sample_seconds=sample_seconds,
            horizon_h=self.horizon_h,
            min_index=min_index,
            min_samples=min_samples,
            draws=500,
        )
        kf_state = {
            "level": float(kf_pred["level"]),
            "rate_per_h": float(kf_pred["rate_per_h"]),
            "level_std": float(kf_pred["level_std"]),
            "rate_std_per_h": float(kf_pred["rate_std_per_h"]),
            "kf_rul_est": float(kf_pred["kf_rul_est"]),
        }
        feats = extract_rul_features(
            arr,
            sample_seconds=sample_seconds,
            component=component,
            kf_state=kf_state,
        ).reshape(1, -1)

        q_gbdt = float(max(0.0, self.model_med.predict(feats)[0]))
        q_lo_raw = float(max(0.0, self.model_low.predict(feats)[0]))
        q_p20_gbdt = (
            float(max(q_lo_raw, self.model_p20.predict(feats)[0]))
            if getattr(self, "model_p20", None) is not None
            else float(0.75 * q_gbdt + 0.25 * q_lo_raw)
        )
        q_hi_raw = float(max(q_gbdt, self.model_high.predict(feats)[0]))

        comp_key = int(round(float(feats[0, -1]))) if feats.shape[1] >= 22 else -1
        if self.use_kalman_ensemble and kf_pred.get("rul_h") is not None:
            w = float(self.ensemble_kf_weight_by_comp.get(comp_key, self.ensemble_kf_weight))
            kf_point = float(min(kf_pred["kf_rul_est"], 150.0))
            q_ens = (1.0 - w) * q_gbdt + w * kf_point
            kf_p20 = float(kf_pred.get("rul_p20_h") if kf_pred.get("rul_p20_h") is not None else kf_point)
            q_p20_ens = (1.0 - w) * q_p20_gbdt + w * kf_p20
        else:
            q_ens = q_gbdt
            q_p20_ens = q_p20_gbdt

        if self.use_bias_correction:
            shift = float(self.bias_correction_by_comp.get(comp_key, self.global_bias_correction_h))
            q_med = float(max(0.0, q_ens - shift))
            q_p20 = float(max(0.0, q_p20_ens - 0.5 * shift))
        else:
            q_med = float(max(0.0, q_ens))
            q_p20 = float(max(0.0, q_p20_ens))

        q_p20 = min(q_p20, q_med)
        q_lo = float(min(q_lo_raw, q_p20))
        q_hi = float(max(q_hi_raw, q_med))

        scale_denom = max(q_hi - q_lo, 0.15 * q_med, 2.5)
        cqr_scale = float(self.cqr_scale_by_comp.get(comp_key, self.cqr_scale))
        base_pad = cqr_scale * scale_denom

        ctx = dict(context_info or {})
        roughness = compute_index_roughness_and_reversals(arr, sample_seconds=sample_seconds)
        eff_rate_h = max(0.65 * slope + 0.35 * max(float(kf_pred["rate_per_h"]), 0.0), 1e-4)
        horizon_est_h = max(0.0, (1.0 - y_now) / eff_rate_h) if y_now < 1.0 else 0.0
        env_info = compute_out_of_envelope_score(
            load_values=ctx.get("load_values"),
            ambient_values=ctx.get("ambient_values"),
            signal_noise=ctx.get("signal_noise"),
            missing_signal_frac=float(ctx.get("missing_signal_frac", 0.0) or 0.0),
            index_series=arr,
            resid_std=roughness["resid_std"],
            reversal_fraction=roughness["reversal_fraction"],
            rate_per_h=slope,
            kf_rate_std=float(kf_pred["rate_std_per_h"]),
            horizon_est_h=horizon_est_h,
            sample_seconds=sample_seconds,
            training_envelope=getattr(self, "training_envelope", DEFAULT_TRAINING_ENVELOPE),
            calibrated_load_range=ctx.get("calibrated_load_range"),
            calibrated_ambient_range=ctx.get("calibrated_ambient_range"),
        )
        w_rule = getattr(self, "widening_rule", DEFAULT_WIDENING_RULE) or DEFAULT_WIDENING_RULE
        widen = widening_multiplier(env_info["score"], w_rule) if apply_envelope_guard else 1.0
        unrel_thr = float(w_rule.get("unreliable_threshold", 1.45))
        trend_noise_thr = float(w_rule.get("trend_only_noise_threshold", 1.10))

        pad = widen * base_pad
        rul_low = float(max(0.0, q_lo - pad))
        rul_high = float(max(q_med, q_hi + pad))

        if self.use_conformal_risk and getattr(self.conformal_risk_calibrator, "is_fitted", False):
            scale_eff = max((q_hi - q_lo) / 3.29, 0.10 * q_med, 1.5)
            risk = float(
                self.conformal_risk_calibrator.calibrate_probs(
                    q_med,
                    scale_eff,
                    horizon_h=self.horizon_h,
                    component_ids=comp_key,
                )
            )
        else:
            raw_risk = float(
                self._raw_horizon_prob(
                    np.array([q_med]), np.array([q_lo]), np.array([q_hi])
                )[0]
            )
            risk = float(self.risk_calibrator.calibrate(raw_risk))
        risk = float(np.clip(risk, 0.0, 1.0))

        q_p25 = min(q_med, max(q_p20, 0.3 * q_med + 0.7 * q_p20))
        if y_now >= 1.25:
            q_med = 0.0
            q_p20 = 0.0
            q_p25 = 0.0
            rul_low = 0.0
            risk = 1.0

        common_env = {
            "rate_per_h": round(float(slope), 5),
            "out_of_envelope_score": float(env_info["score"]),
            "envelope_breakdown": env_info,
            "widening_factor": round(float(widen), 3),
            "kf_rul_h": round(float(kf_pred["kf_rul_est"]), 4),
            "gbdt_rul_h": round(q_gbdt, 4),
            "prior_rul": getattr(self, "prior_rul_h", None),
        }

        if apply_envelope_guard and y_now < 1.25:
            # 1. Severely out of envelope (context/noise/reversal): withhold unreliable prediction
            is_severe_ood = float(env_info["reliability_score"]) >= unrel_thr
            if is_severe_ood:
                return {
                    "status": "degrading",
                    "reason": "not_reliable",
                    "rul_display_mode": "withheld",
                    "rul_reliable": False,
                    "rul_h": None,
                    "rul_p20_h": None,
                    "rul_p25_h": None,
                    "rul_low_h": None,
                    "rul_high_h": None,
                    "risk_in_horizon": round(risk, 4),
                    **common_env,
                }

            # 2. Long horizon beyond training range: show lower bound or trend instead of a point
            if env_info["horizon_beyond_training"] and y_now < 0.85:
                if float(env_info["noise_score"]) >= trend_noise_thr or eff_rate_h <= 1e-4:
                    return {
                        "status": "degrading",
                        "reason": "beyond_training_range",
                        "rul_display_mode": "trend",
                        "rul_reliable": True,
                        "rul_h": None,
                        "rul_p20_h": None,
                        "rul_p25_h": None,
                        "rul_low_h": None,
                        "rul_high_h": None,
                        "risk_in_horizon": round(risk, 4),
                        **common_env,
                    }
                train_max_h = float(env_info["train_max_horizon_h"])
                upper_rate = eff_rate_h + 1.65 * max(float(kf_pred["rate_std_per_h"]), 0.25 * eff_rate_h) * math.sqrt(widen)
                phys_lower = max(0.0, (1.0 - y_now) / max(upper_rate, 1e-4))
                cqr_lower = max(0.0, q_lo - 0.5 * base_pad)
                lb = float(min(max(cqr_lower, 0.25 * train_max_h), phys_lower, 0.85 * train_max_h))
                return {
                    "status": "degrading",
                    "reason": "beyond_training_range",
                    "rul_display_mode": "lower_bound",
                    "rul_reliable": True,
                    "rul_h": None,
                    "rul_p20_h": None,
                    "rul_p25_h": None,
                    "rul_low_h": round(max(0.0, lb), 4),
                    "rul_high_h": None,
                    "risk_in_horizon": round(risk, 4),
                    **common_env,
                }

        return {
            "status": "degrading",
            "reason": "degrading",
            "rul_display_mode": "point",
            "rul_reliable": True,
            "rul_h": round(q_med, 4),
            "rul_p20_h": round(min(q_p20, q_med), 4),
            "rul_p25_h": round(min(q_p25, q_med), 4),
            "rul_low_h": round(min(rul_low, min(q_p20, q_med)), 4),
            "rul_high_h": round(max(q_med, rul_high), 4),
            "risk_in_horizon": round(risk, 4),
            **common_env,
        }

    def save(self, model_dir: str | Path) -> Path:
        """Persist fitted CQR ensemble forecaster and conformal calibrator to disk."""
        out_path = Path(model_dir) / "rul_forecaster.joblib"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "confidence": self.confidence,
                "horizon_h": self.horizon_h,
                "random_state": self.random_state,
                "point_quantile": self.point_quantile,
                "use_kalman_ensemble": self.use_kalman_ensemble,
                "use_bias_correction": self.use_bias_correction,
                "use_conformal_risk": self.use_conformal_risk,
                "model_med": self.model_med,
                "model_p20": self.model_p20,
                "model_low": self.model_low,
                "model_high": self.model_high,
                "risk_calibrator": self.risk_calibrator,
                "conformal_risk_calibrator": self.conformal_risk_calibrator,
                "cqr_scale": self.cqr_scale,
                "cqr_scale_by_comp": self.cqr_scale_by_comp,
                "ensemble_kf_weight": self.ensemble_kf_weight,
                "ensemble_kf_weight_by_comp": self.ensemble_kf_weight_by_comp,
                "global_bias_correction_h": self.global_bias_correction_h,
                "bias_correction_by_comp": self.bias_correction_by_comp,
                "prior_rul_h": self.prior_rul_h,
                "training_envelope": self.training_envelope,
                "widening_rule": self.widening_rule,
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
            point_quantile=float(payload.get("point_quantile", 0.38)),
            use_kalman_ensemble=bool(payload.get("use_kalman_ensemble", True)),
            use_bias_correction=bool(payload.get("use_bias_correction", True)),
            use_conformal_risk=bool(payload.get("use_conformal_risk", True)),
        )
        obj.model_med = payload["model_med"]
        obj.model_p20 = payload.get("model_p20") or payload.get("model_p25")
        obj.model_low = payload["model_low"]
        obj.model_high = payload["model_high"]
        obj.risk_calibrator = payload["risk_calibrator"]
        obj.conformal_risk_calibrator = payload.get(
            "conformal_risk_calibrator", obj.conformal_risk_calibrator
        )
        obj.cqr_scale = float(payload["cqr_scale"])
        obj.cqr_scale_by_comp = {
            int(k): float(v) for k, v in payload.get("cqr_scale_by_comp", {}).items()
        }
        obj.ensemble_kf_weight = float(payload.get("ensemble_kf_weight", 0.20))
        obj.ensemble_kf_weight_by_comp = {
            int(k): float(v)
            for k, v in payload.get("ensemble_kf_weight_by_comp", {}).items()
        }
        obj.global_bias_correction_h = float(payload.get("global_bias_correction_h", 0.0))
        obj.bias_correction_by_comp = {
            int(k): float(v)
            for k, v in payload.get("bias_correction_by_comp", {}).items()
        }
        obj.prior_rul_h = payload.get("prior_rul_h")
        obj.training_envelope = dict(payload.get("training_envelope") or DEFAULT_TRAINING_ENVELOPE)
        obj.widening_rule = dict(payload.get("widening_rule") or DEFAULT_WIDENING_RULE)
        obj.is_fitted = True
        return obj
