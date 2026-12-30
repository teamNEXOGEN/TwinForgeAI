"""Causal preprocessing: backward time-grid alignment, validation, and quality flags."""

from .align import align
from .quality_flags import (
    FLAG_MISSING,
    FLAG_OK,
    FLAG_OUT_OF_RANGE,
    FLAG_STUCK,
    QUALITY_OK,
    QUALITY_REDUCED,
    QUALITY_UNKNOWN,
    component_quality_status,
    summarize_quality_flags,
)
from .validate import validate

__all__ = [
    "FLAG_MISSING",
    "FLAG_OK",
    "FLAG_OUT_OF_RANGE",
    "FLAG_STUCK",
    "QUALITY_OK",
    "QUALITY_REDUCED",
    "QUALITY_UNKNOWN",
    "align",
    "component_quality_status",
    "summarize_quality_flags",
    "validate",
]
