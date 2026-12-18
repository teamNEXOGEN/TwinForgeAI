"""Tests for digital twin state, component health, and graph."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.profile import load_profile
from twinforge.twin import ComponentGraph, StateHistory, TwinState, overall_asset_health, update


class TestTwin(unittest.TestCase):
    def test_update_and_unknown_preserves_health(self) -> None:
        profile = load_profile()
        twin = TwinState(asset_id=profile["asset_id"])
        row = pd.Series({
            "timestamp": pd.Timestamp("2027-01-01T00:00:00"),
            "load": 0.8,
            "ambient_temp": 28.0,
            **{s: 1.0 for s in profile["signals"] if s not in ("load", "ambient_temp")},
        })
        flags = {s: "ok" for s in profile["signals"]}
        expected = {s: 1.0 for s in profile["signals"] if s not in ("load", "ambient_temp")}
        scores = {c: 0.5 for c in profile["components"]}
        alerts = {c: False for c in profile["components"]}
        index = {c: 0.1 for c in profile["components"]}

        update(twin, row, flags, expected, scores, alerts, index, profile)
        self.assertEqual(twin.components["bearing"].health, 90.0)
        self.assertEqual(overall_asset_health(twin.components), 90.0)

        dead_flags = {**flags, "vibration": "missing", "bearing_temp": "missing"}
        update(twin, row, dead_flags, expected, {**scores, "bearing": 9.0}, {**alerts, "bearing": True}, {**index, "bearing": 0.9}, profile)
        self.assertEqual(twin.components["bearing"].data_quality, "unknown")
        self.assertEqual(twin.components["bearing"].health, 90.0)
        self.assertFalse(twin.components["bearing"].alert)

    def test_graph_and_state_history(self) -> None:
        g = ComponentGraph()
        self.assertIn("bearing", g.descendants("motor"))
        self.assertEqual(g.most_upstream(["bearing", "shaft", "motor"]), ["motor"])
        hist = StateHistory(max_len=3)
        for i in range(5):
            hist.append({"timestamp": f"t{i}", "components": {}, "signals": {}})
        self.assertEqual(len(hist), 3)


if __name__ == "__main__":
    unittest.main()
