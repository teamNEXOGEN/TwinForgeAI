"""Degradation indexing, RUL forecasting, risk scoring, uncertainty bands, and calibration."""

from .calibration import ConformalRiskCalibrator, RiskCalibrator
from .envelope import (
    DEFAULT_TRAINING_ENVELOPE,
    DEFAULT_WIDENING_RULE,
    compute_index_roughness_and_reversals,
    compute_out_of_envelope_score,
    compute_signal_noise_stats,
    fit_validation_widening_rule,
    widening_multiplier,
)
from .forecaster import RULForecaster, extract_rul_features
from .risk import failure_risk_in_horizon, risk_level_label
from .rul import estimate_rul, fit_theilsen_trend, health_from_index
from .state_space import KalmanDegradationFilter
from .trend import clear_forecaster_cache, degradation_index, forecast, get_default_forecaster
from .uncertainty import (
    rul_confidence_interval,
    slope_uncertainty_spread,
    trajectory_band,
)

__all__ = [
    "ConformalRiskCalibrator",
    "DEFAULT_TRAINING_ENVELOPE",
    "DEFAULT_WIDENING_RULE",
    "KalmanDegradationFilter",
    "RULForecaster",
    "RiskCalibrator",
    "clear_forecaster_cache",
    "compute_index_roughness_and_reversals",
    "compute_out_of_envelope_score",
    "compute_signal_noise_stats",
    "degradation_index",
    "estimate_rul",
    "extract_rul_features",
    "failure_risk_in_horizon",
    "fit_theilsen_trend",
    "fit_validation_widening_rule",
    "forecast",
    "get_default_forecaster",
    "health_from_index",
    "risk_level_label",
    "rul_confidence_interval",
    "slope_uncertainty_spread",
    "trajectory_band",
    "widening_multiplier",
]
