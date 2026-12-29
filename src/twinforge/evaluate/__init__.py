"""Evaluation and performance measurement package (ground truth read-only)."""

from .calibration import (
    brier_score,
    calibration_summary,
    expected_calibration_error,
    reliability_bins,
)
from .detection_latency import (
    detection_delay,
    detection_lead_time,
    false_alarm_episodes,
)
from .latency import (
    check_latency_targets,
    latency_summary,
    measure_latency,
)
from .metrics import (
    brier,
    classification_metrics,
    component_state_accuracy,
    detection,
    fault_localization_accuracy,
    fault_localization_precision_recall,
    state_estimation_mae,
    whatif_decision_metrics,
)
from .report import (
    REQUIRED_STRESS_TESTS,
    build_evaluation_report,
    evaluate_stress_tests,
    format_markdown_summary,
    save_json_report,
    save_markdown_report,
)
from .robustness import (
    evaluate_disruption_run,
    evaluate_robustness_suite,
    robustness_score,
)
from .rul_error import (
    alpha_lambda_accuracy,
    evaluate_rul,
    missed_failure_rate,
    prognostic_horizon,
    relative_accuracy,
    rul_coverage,
    rul_early_late_mae,
    rul_mae,
    rul_signed_error,
    trajectory_mae,
)

__all__ = [
    "REQUIRED_STRESS_TESTS",
    "alpha_lambda_accuracy",
    "brier",
    "brier_score",
    "build_evaluation_report",
    "calibration_summary",
    "check_latency_targets",
    "classification_metrics",
    "component_state_accuracy",
    "detection",
    "detection_delay",
    "detection_lead_time",
    "evaluate_disruption_run",
    "evaluate_robustness_suite",
    "evaluate_rul",
    "evaluate_stress_tests",
    "expected_calibration_error",
    "false_alarm_episodes",
    "fault_localization_accuracy",
    "fault_localization_precision_recall",
    "format_markdown_summary",
    "latency_summary",
    "measure_latency",
    "missed_failure_rate",
    "prognostic_horizon",
    "relative_accuracy",
    "reliability_bins",
    "robustness_score",
    "rul_coverage",
    "rul_early_late_mae",
    "rul_mae",
    "rul_signed_error",
    "save_json_report",
    "save_markdown_report",
    "state_estimation_mae",
    "trajectory_mae",
    "whatif_decision_metrics",
]
