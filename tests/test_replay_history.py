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


if __name__ == "__main__":
    unittest.main()
