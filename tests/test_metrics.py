"""Tests for evaluation metrics (detection, brier, MAE, localization, what-if)."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.evaluate import (
    brier,
    classification_metrics,
    detection,
    fault_localization_accuracy,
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


if __name__ == "__main__":
    unittest.main()
