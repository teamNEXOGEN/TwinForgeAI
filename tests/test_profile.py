"""Tests for asset profile loading and validation."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.profile import DEFAULT_PUMP_PROFILE, health_signals, load_profile, validate_profile


class TestProfile(unittest.TestCase):
    def test_load_default_pump_profile(self) -> None:
        profile = load_profile()
        self.assertEqual(profile["asset_id"], "centrifugal_pump_01")
        self.assertEqual(len(profile["components"]), 9)
        hs = health_signals(profile)
        self.assertNotIn("load", hs)
        self.assertNotIn("ambient_temp", hs)
        self.assertIn("vibration", hs)

    def test_rejects_unknown_component_signal(self) -> None:
        bad = {
            **DEFAULT_PUMP_PROFILE,
            "components": {"bearing": {"signals": ["nonexistent_signal"], "feeds": []}},
        }
        with self.assertRaises(ValueError):
            validate_profile(bad)

    def test_rejects_unknown_feed_target(self) -> None:
        bad = {
            **DEFAULT_PUMP_PROFILE,
            "components": {"bearing": {"signals": ["vibration"], "feeds": ["ghost_part"]}},
        }
        with self.assertRaises(ValueError):
            validate_profile(bad)

    def test_load_profile_rejects_empty_custom_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty.yaml"
            empty.write_text("", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_profile(empty)


if __name__ == "__main__":
    unittest.main()
