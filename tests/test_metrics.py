"""Tests for evaluation metrics (detection, brier, MAE, localization, what-if)."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.evaluate import (
    alpha_lambda_accuracy,
    brier,
    classification_metrics,
    detection,
    evaluate_rul,
    fault_localization_accuracy,
    prognostic_horizon,
    relative_accuracy,
    state_estimation_mae,
    whatif_decision_metrics,
)


class TestMetrics(unittest.TestCase):
    def test_detection_and_classification_metrics(self) -> None:
        alert = [False, True, False, False, True, True]
        damaged = [False, False, False, True, True, True]
        det = detection(alert, damaged, minutes_per_sample=1.0)
        self.assertEqual(det["precision"], 2 / 3)
        self.assertEqual(det["recall"], 2 / 3)
        self.assertEqual(det["delay_min"], 1.0)
        self.assertGreater(det["false_alarms_per_day"], 0.0)

        cm = classification_metrics([0, 1, 1], [0, 1, 0])
        self.assertEqual(cm["tp"], 1)
        self.assertEqual(cm["fn"], 1)

    def test_brier_mae_localization_and_whatif_metrics(self) -> None:
        self.assertAlmostEqual(brier([0.0, 1.0], [0, 1]), 0.0)
        mae = state_estimation_mae({"vibration": [2.0, 3.0]}, {"vibration": [2.0, 2.5]})
        self.assertAlmostEqual(mae["overall_mae"], 0.25)
        loc = fault_localization_accuracy(["bearing", "motor"], ["bearing", "impeller"], [True, True])
        self.assertEqual(loc["accuracy"], 0.5)
        wi = whatif_decision_metrics([0.2, 0.4], [0.2, 0.4], 24.0, 4.0, 5.0, 50.0)
        self.assertEqual(wi["downtime_avoided_h"], 20.0)
        self.assertFalse(wi["failure_occurred"])

        # Negative timing margin must enforce failure_occurred=True and zero downtime_avoided_h
        wi_late = whatif_decision_metrics(
            [0.2, 0.4],
            [0.2, 0.4],
            downtime_run_to_failure_h=24.0,
            downtime_planned_h=4.0,
            repair_cost=5.0,
            failure_cost=50.0,
            failure_occurred=False,
            maintenance_time_h=20.0,
            failure_time_h=14.0,
        )
        self.assertFalse(wi_late["maintained_before_failure"])
        self.assertLess(wi_late["timing_margin_h"], 0.0)
        self.assertTrue(wi_late["failure_occurred"])
        self.assertEqual(wi_late["downtime_avoided_h"], 0.0)
        self.assertLessEqual(wi_late["cost_saved_vs_run_to_failure"], 0.0)

    def test_prognostic_horizon_alpha_lambda_and_relative_accuracy(self) -> None:
        true_rul = [30.0, 24.0, 18.0, 12.0, 6.0, 2.0]
        pred_rul = [40.0, 25.0, 17.0, 11.5, 6.2, 2.1]
        ph = prognostic_horizon(pred_rul, true_rul, alpha=0.15)
        self.assertEqual(ph["prognostic_horizon_h"], 24.0)
        al = alpha_lambda_accuracy(pred_rul, true_rul, alpha=0.25)
        self.assertAlmostEqual(al["alpha_lambda_accuracy"], 5.0 / 6.0, places=4)
        cra = relative_accuracy(pred_rul, true_rul)
        self.assertGreater(cra, 0.85)
        summary = evaluate_rul(pred_rul, true_rul)
        self.assertEqual(summary["prognostic_horizon_h"], 24.0)
        self.assertAlmostEqual(summary["relative_accuracy"], cra, places=6)


if __name__ == "__main__":
    unittest.main()
