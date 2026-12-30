"""Tests for historical failure replay auditing."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.twin import replay_historical_failure


class TestReplayHistory(unittest.TestCase):
    def test_replay_detects_early_warning_lead_time(self) -> None:
        snaps = [
            {"timestamp": "2027-01-01T00:00:00", "components": {"bearing": {"health": 98.0, "index": 0.02, "alert": False, "data_quality": "ok"}}},
            {"timestamp": "2027-01-01T12:00:00", "components": {"bearing": {"health": 72.0, "index": 0.28, "alert": True, "data_quality": "ok"}}},
            {"timestamp": "2027-01-02T06:00:00", "components": {"bearing": {"health": 0.0, "index": 1.0, "alert": True, "data_quality": "ok"}}},
        ]
        audit = replay_historical_failure(
            snaps,
            component="bearing",
            failure_timestamp="2027-01-02T06:00:00",
            required_lead_time_h=12.0,
        )
        self.assertTrue(audit["warned_earlier"])
        self.assertEqual(audit["warning_lead_time_h"], 18.0)
        self.assertTrue(audit["actionable_before_lead_time"])

    def test_replay_computes_earlier_than_fixed_threshold_callout(self) -> None:
        snaps = [
            {
                "timestamp": "2027-01-01T00:00:00",
                "components": {"bearing": {"health": 98.0, "index": 0.02, "alert": False, "data_quality": "ok"}},
                "signals": {"vibration": {"value": 2.0}, "bearing_temp": {"value": 42.0}},
            },
            {
                "timestamp": "2027-01-01T10:00:00",
                "components": {"bearing": {"health": 82.0, "index": 0.18, "alert": True, "data_quality": "ok"}},
                "signals": {"vibration": {"value": 3.4}, "bearing_temp": {"value": 56.0}},
            },
            {
                "timestamp": "2027-01-01T17:30:00",
                "components": {"bearing": {"health": 55.0, "index": 0.45, "alert": True, "data_quality": "ok"}},
                "signals": {"vibration": {"value": 4.9}, "bearing_temp": {"value": 70.0}},
            },
            {
                "timestamp": "2027-01-02T06:00:00",
                "components": {"bearing": {"health": 0.0, "index": 1.0, "alert": True, "data_quality": "ok"}},
                "signals": {"vibration": {"value": 6.2}, "bearing_temp": {"value": 78.0}},
            },
        ]
        audit = replay_historical_failure(
            snaps,
            component="bearing",
            failure_timestamp="2027-01-02T06:00:00",
            required_lead_time_h=12.0,
        )
        self.assertEqual(audit["earliest_warning_timestamp"], "2027-01-01T10:00:00")
        self.assertEqual(audit["threshold_alarm_timestamp"], "2027-01-01T17:30:00")
        self.assertEqual(audit["threshold_alarm_signal"], "vibration")
        self.assertEqual(audit["earlier_than_threshold_h"], 7.5)
        self.assertEqual(audit["warned_earlier_callout"], "warned 7.5 h earlier than the threshold alarm")


if __name__ == "__main__":
    unittest.main()
