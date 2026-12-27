"""TwinForgeAI: Critical Infrastructure Digital Twin & Failure Prediction package."""

from .engine import CalibrationError, Engine
from .profile import (
    DEFAULT_DEMO_PROFILE,
    DEFAULT_PUMP_PROFILE,
    health_signals,
    load_profile,
    validate_profile,
)

__version__ = "0.1.0"

__all__ = [
    "CalibrationError",
    "DEFAULT_DEMO_PROFILE",
    "DEFAULT_PUMP_PROFILE",
    "Engine",
    "__version__",
    "health_signals",
    "load_profile",
    "validate_profile",
]
