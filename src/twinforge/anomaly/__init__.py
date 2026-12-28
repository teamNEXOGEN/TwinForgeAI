"""Anomaly detection, causal fault localization, failure rules, and sensor-fault isolation."""

from .causal import (
    DEFAULT_PUMP_GRAPH,
    build_dependency_graph,
    trace_causal_fault,
    trace_propagation,
    upstream_components,
)
from .classifier import (
    PumpFaultClassifier,
    extract_fault_features,
    trailing_z_std,
)
from .diagnose import (
    DiagnosisHysteresis,
    classify_component_roles,
    diagnose_fault,
    top_deviating_signals,
)
from .failure_rules import (
    PUMP_FAILURE_SIGNATURES,
    FailureSignature,
    match_failure_modes,
)
from .sensor_fault import (
    DEFAULT_COUPLED_GROUPS,
    classify_sensor_vs_asset,
    detect_sensor_drift,
)
# Imported after .diagnose so `from twinforge.anomaly import diagnose` resolves to the function.
from .detector import (
    alerts,
    detect_spikes,
    diagnose,
    score,
    signed_z_scores,
)

__all__ = [
    "DEFAULT_COUPLED_GROUPS",
    "DEFAULT_PUMP_GRAPH",
    "DiagnosisHysteresis",
    "FailureSignature",
    "PUMP_FAILURE_SIGNATURES",
    "PumpFaultClassifier",
    "alerts",
    "build_dependency_graph",
    "classify_component_roles",
    "classify_sensor_vs_asset",
    "detect_sensor_drift",
    "detect_spikes",
    "diagnose",
    "diagnose_fault",
    "extract_fault_features",
    "match_failure_modes",
    "score",
    "signed_z_scores",
    "top_deviating_signals",
    "trace_causal_fault",
    "trace_propagation",
    "trailing_z_std",
    "upstream_components",
]
