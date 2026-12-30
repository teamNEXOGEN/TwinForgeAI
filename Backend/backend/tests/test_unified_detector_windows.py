"""Unit tests verifying single detector windows (no adapter override) and zero false alarms on sensor disruption."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.twinforge_adapter import TwinForgeAdapter


REPO_ROOT = Path(__file__).resolve().parents[3]


class TestUnifiedDetectorWindowsAndSensorZeroAlarms(unittest.TestCase):
    def test_adapter_uses_shared_config_windows_without_override(self) -> None:
        asset_cfg = yaml.safe_load((REPO_ROOT / "config" / "asset_profile.yaml").read_text(encoding="utf-8"))
        thr_cfg = yaml.safe_load((REPO_ROOT / "config" / "thresholds.yaml").read_text(encoding="utf-8"))
        mdl_cfg = yaml.safe_load((REPO_ROOT / "config" / "model_config.yaml").read_text(encoding="utf-8"))

        expected_smooth = int(asset_cfg["anomaly"]["smooth"])
        expected_persist = int(asset_cfg["anomaly"]["persist"])
        self.assertEqual(expected_smooth, 10)
        self.assertEqual(expected_persist, 4)
        self.assertEqual(int(thr_cfg["anomaly"]["smooth"]), expected_smooth)
        self.assertEqual(int(thr_cfg["anomaly"]["persist"]), expected_persist)
        self.assertEqual(int(mdl_cfg["anomaly"]["smooth"]), expected_smooth)
        self.assertEqual(int(mdl_cfg["anomaly"]["persist"]), expected_persist)

        adapter = TwinForgeAdapter(seed=42)
        self.assertEqual(int(adapter.profile["anomaly"]["smooth"]), expected_smooth)
        self.assertEqual(int(adapter.profile["anomaly"]["persist"]), expected_persist)

    def test_sensor_stuck_dropout_drift_produce_zero_asset_alarms(self) -> None:
        adapter = TwinForgeAdapter(seed=102)
        for scn, expected_quality in (
            ("sensor_stuck", "stuck"),
            ("sensor_dropout", "dropout"),
            ("sensor_drift", "drift"),
        ):
            adapter.reset()
            s0 = adapter.inject(scn)
            states = [s0] + [adapter.step() for _ in range(47)]
            rows = list(adapter.truth.rows)
            self.assertEqual(sum(1 for r in rows if r["detected"]), 0, f"{scn} raised asset alarm(s)")
            self.assertEqual(adapter.metrics()["false_alarm_rate"], 0.0, scn)
            self.assertTrue(
                all(c["status"] == "normal" for st in states for c in st["components"]),
                f"{scn} set a pump component non-normal",
            )
            self.assertTrue(
                any(expected_quality in st["quality"].values() for st in states),
                f"{scn} missing expected quality '{expected_quality}'",
            )
            self.assertTrue(
                any(st["diagnosis"] and st["diagnosis"]["sensor_fault"] for st in states),
                f"{scn} never diagnosed sensor_fault",
            )

    def test_live_eval_artifacts_present_and_well_formed(self) -> None:
        sweep_path = REPO_ROOT / "results" / "live_window_sweep.json"
        metrics_path = REPO_ROOT / "results" / "live_metrics.json"
        timelines_path = REPO_ROOT / "results" / "live_timelines.json"
        self.assertTrue(sweep_path.is_file())
        self.assertTrue(metrics_path.is_file())
        self.assertTrue(timelines_path.is_file())

        sweep = json.loads(sweep_path.read_text(encoding="utf-8"))
        self.assertEqual(len(sweep["sweep"]), 9)
        self.assertEqual(sweep["chosen"]["smooth"], 10)
        self.assertEqual(sweep["chosen"]["persist"], 4)

        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        self.assertEqual(metrics["overall"]["sensor_disruption_asset_alarms"], 0)
        self.assertEqual(metrics["overall"]["nonfault_false_alarm_rate"], 0.0)
        for scenario in (
            "normal_operation",
            "high_load_normal",
            "sensor_stuck",
            "sensor_dropout",
            "sensor_drift",
        ):
            self.assertEqual(metrics["per_scenario"][scenario]["false_alarm_rate"], 0.0)


if __name__ == "__main__":
    unittest.main()
