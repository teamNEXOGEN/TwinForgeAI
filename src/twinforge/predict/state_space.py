"""Causal 2-state local-linear-trend Kalman degradation filter and state-space RUL predictor."""

from __future__ import annotations

from collections.abc import Sequence
import math
from typing import Any

import numpy as np


def _estimate_obs_variance(arr: np.ndarray, floor: float = 2e-5) -> float:
    """Causally estimate scalar observation noise variance from local second differences."""
    n = len(arr)
    if n < 6:
        return max(floor, 1e-4)
    tail = arr[-min(n, 180) :]
    d2 = np.diff(tail, n=2)
    if len(d2) == 0:
        return max(floor, 1e-4)
    # Robust MAD estimator scaled for Gaussian 2nd difference sqrt(6)*sigma
    mad = float(np.median(np.abs(d2 - np.median(d2))))
    sigma = (mad * 1.4826) / math.sqrt(6.0)
    var = sigma * sigma
    return float(max(floor, min(var, 0.02)))


class KalmanDegradationFilter:
    """Causal 2-state [level, rate_per_h] Kalman filter on a 1D degradation index series.

    Uses a continuous-white-noise acceleration model discretized at `dt = sample_seconds / 3600`
    hours, with strictly causal running measurement noise estimation from prior differences.
    """

    def __init__(
        self,
        q_level: float = 1e-5,
        q_rate: float = 2.5e-5,
        obs_var_floor: float = 8e-4,
        limit: float = 1.0,
    ):
        self.q_level = float(q_level)
        self.q_rate = float(q_rate)
        self.obs_var_floor = float(obs_var_floor)
        self.limit = float(limit)

    def filter_series(
        self,
        y_series: Sequence[float] | np.ndarray,
        sample_seconds: float = 60.0,
    ) -> dict[str, np.ndarray]:
        """Run a strictly causal forward Kalman pass and return per-step filtered arrays."""
        arr = np.asarray(y_series, dtype=float)
        n = len(arr)
        levels = np.full(n, np.nan, dtype=float)
        rates = np.full(n, np.nan, dtype=float)
        level_stds = np.full(n, np.nan, dtype=float)
        rate_stds = np.full(n, np.nan, dtype=float)
        rul_ests = np.full(n, np.nan, dtype=float)

        if n == 0:
            return {
                "level": levels,
                "rate_per_h": rates,
                "level_std": level_stds,
                "rate_std_per_h": rate_stds,
                "kf_rul_est": rul_ests,
            }

        dt = max(float(sample_seconds), 1.0) / 3600.0
        dt2 = dt * dt
        dt3 = dt2 * dt
        q00 = self.q_rate * (dt3 / 3.0) + self.q_level * dt
        q01 = self.q_rate * (dt2 / 2.0)
        q11 = self.q_rate * dt

        # Initialize state from first finite observation
        first_valid = int(np.argmax(~np.isnan(arr))) if np.any(~np.isnan(arr)) else -1
        if first_valid < 0:
            return {
                "level": levels,
                "rate_per_h": rates,
                "level_std": level_stds,
                "rate_std_per_h": rate_stds,
                "kf_rul_est": rul_ests,
            }

        x0 = float(arr[first_valid])
        x1 = 0.0
        p00 = 1e-3
        p01 = 0.0
        p11 = 2e-4

        # Causal online running MAD proxy on 2nd differences
        d2_buf: list[float] = []
        y_hist: list[float] = []
        r_var = max(self.obs_var_floor, 8e-4)

        for i in range(first_valid, n):
            # Predict step (skip predict on very first sample)
            if i > first_valid:
                x0_pred = x0 + dt * x1
                x1_pred = x1
                np00 = p00 + 2.0 * dt * p01 + dt2 * p11 + q00
                np01 = p01 + dt * p11 + q01
                np11 = p11 + q11
                x0, x1 = x0_pred, x1_pred
                p00, p01, p11 = np00, np01, np11

            y_obs = float(arr[i])
            if not math.isnan(y_obs):
                y_hist.append(y_obs)
                if len(y_hist) >= 3:
                    d2_val = y_hist[-1] - 2.0 * y_hist[-2] + y_hist[-3]
                    d2_buf.append(abs(d2_val))
                    if len(d2_buf) > 120:
                        d2_buf.pop(0)
                    if len(d2_buf) >= 12 and (len(y_hist) % 10 == 0 or len(y_hist) == 14):
                        # Median absolute 2nd diff calibrated to Gaussian obs noise
                        med_d2 = float(np.median(d2_buf))
                        sig = (med_d2 * 1.4826) / math.sqrt(6.0)
                        r_var = float(max(self.obs_var_floor, min(sig * sig, 0.02)))

                # Kalman update
                s_inn = p00 + r_var
                k0 = p00 / s_inn
                k1 = p01 / s_inn
                innov = y_obs - x0
                x0 = x0 + k0 * innov
                x1 = x1 + k1 * innov
                # Joseph-equivalent simplified symmetric 2x2 covariance update
                new_p00 = (1.0 - k0) * p00
                new_p01 = (1.0 - k0) * p01
                new_p11 = max(1e-9, p11 - k1 * p01)
                p00 = max(1e-9, new_p00)
                p01 = new_p01
                p11 = new_p11

            levels[i] = x0
            rates[i] = x1
            level_stds[i] = math.sqrt(max(p00, 0.0))
            rate_stds[i] = math.sqrt(max(p11, 0.0))
            rem = max(0.0, self.limit - x0)
            if x1 > 1e-4:
                rul_ests[i] = min(rem / x1, 150.0)
            else:
                rul_ests[i] = 150.0 if rem > 0.0 else 0.0

        return {
            "level": levels,
            "rate_per_h": rates,
            "level_std": level_stds,
            "rate_std_per_h": rate_stds,
            "kf_rul_est": rul_ests,
        }

    def filter_last(
        self,
        y_series: Sequence[float] | np.ndarray,
        sample_seconds: float = 60.0,
    ) -> dict[str, float]:
        """Return latest causal Kalman filter state [level, rate, stds, point RUL]."""
        res = self.filter_series(y_series, sample_seconds=sample_seconds)
        valid = np.flatnonzero(~np.isnan(res["level"]))
        if len(valid) == 0:
            return {
                "level": 0.0,
                "rate_per_h": 0.0,
                "level_std": 0.05,
                "rate_std_per_h": 0.02,
                "kf_rul_est": 150.0,
            }
        idx = int(valid[-1])
        return {
            "level": float(res["level"][idx]),
            "rate_per_h": float(res["rate_per_h"][idx]),
            "level_std": float(res["level_std"][idx]),
            "rate_std_per_h": float(res["rate_std_per_h"][idx]),
            "kf_rul_est": float(res["kf_rul_est"][idx]),
        }

    def predict_rul(
        self,
        y_series: Sequence[float] | np.ndarray,
        sample_seconds: float = 60.0,
        horizon_h: float = 24.0,
        limit: float | None = None,
        min_index: float = 0.15,
        min_samples: int = 60,
        draws: int = 1000,
        seed: int = 42,
    ) -> dict[str, Any]:
        """Produce full causal state-space RUL quantiles and failure probability within horizon_h."""
        arr = np.asarray(y_series, dtype=float)
        finite = arr[~np.isnan(arr)]
        lim = self.limit if limit is None else float(limit)
        st = self.filter_last(arr, sample_seconds=sample_seconds)

        if len(finite) == 0 or float(finite[-1]) < float(min_index):
            return {
                "status": "no_trend",
                "reason": "healthy",
                "rul_h": None,
                "rul_p20_h": None,
                "rul_low_h": None,
                "rul_high_h": None,
                "risk_in_horizon": 0.0,
                **st,
            }

        if len(finite) < int(min_samples) or st["rate_per_h"] <= 0.0:
            return {
                "status": "no_trend",
                "reason": "no_trend",
                "rul_h": None,
                "rul_p20_h": None,
                "rul_low_h": None,
                "rul_high_h": None,
                "risk_in_horizon": None,
                **st,
            }

        left = max(0.0, lim - st["level"])
        if left <= 0.0 or float(finite[-1]) >= 1.25:
            return {
                "status": "degrading",
                "reason": "degrading",
                "rul_h": 0.0,
                "rul_p20_h": 0.0,
                "rul_low_h": 0.0,
                "rul_high_h": 0.0,
                "risk_in_horizon": 1.0,
                **st,
            }

        rng = np.random.default_rng(seed)
        lvl_draws = rng.normal(st["level"], max(st["level_std"], 1e-4), int(draws))
        # Inflate rate uncertainty slightly for unmodeled acceleration between step k and EoL
        rate_sigma = max(st["rate_std_per_h"], 0.18 * st["rate_per_h"], 1e-3)
        rate_draws = rng.normal(st["rate_per_h"], rate_sigma, int(draws))
        rate_draws = np.maximum(rate_draws, 0.25 * st["rate_per_h"])

        rul_draws = np.maximum(0.0, lim - lvl_draws) / np.maximum(rate_draws, 1e-4)
        rul_p10 = float(np.quantile(rul_draws, 0.05))
        rul_p20 = float(np.quantile(rul_draws, 0.20))
        rul_p50 = float(np.quantile(rul_draws, 0.50))
        rul_p90 = float(np.quantile(rul_draws, 0.95))
        risk = float(np.mean(rul_draws <= float(horizon_h)))

        return {
            "status": "degrading",
            "reason": "degrading",
            "rul_h": round(rul_p50, 4),
            "rul_p20_h": round(min(rul_p20, rul_p50), 4),
            "rul_low_h": round(min(rul_p10, rul_p20), 4),
            "rul_high_h": round(max(rul_p50, rul_p90), 4),
            "risk_in_horizon": round(float(np.clip(risk, 0.0, 1.0)), 4),
            **st,
        }
