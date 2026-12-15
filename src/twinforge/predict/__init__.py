"""Degradation indexing, RUL forecasting, risk scoring, uncertainty bands, and calibration."""

from .calibration import RiskCalibrator
from .risk import failure_risk_in_horizon, risk_level_label
from .rul import estimate_rul, fit_theilsen_trend, health_from_index
from .trend import degradation_index, forecast
from .uncertainty import (
    rul_confidence_interval,
    slope_uncertainty_spread,
    trajectory_band,
)

__all__ = [
    "RiskCalibrator",
    "degradation_index",
    "estimate_rul",
    "failure_risk_in_horizon",
    "fit_theilsen_trend",
    "forecast",
    "health_from_index",
    "risk_level_label",
    "rul_confidence_interval",
    "slope_uncertainty_spread",
    "trajectory_band",
]
