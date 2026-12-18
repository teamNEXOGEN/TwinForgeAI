"""Integration tests for the three mandatory challenges: A1, A2, and A3."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge import Engine
from twinforge.evaluate import detection
from twinforge.simulate import generate_pump, run_scenario
from twinforge.whatif import compare_scenarios


def _feed_engine(engine: Engine, df: pd.DataFrame, chunk: int = 30) -> dict:
    engine.reset()
    snap: dict = {}
    for i in range(0, len(df), chunk):
        snap = engine.ingest(df.iloc[i : i + chunk].to_dict("records"))
    return snap


class TestA1A2A3Scenarios(unittest.TestCase):
    """Mandatory challenge integration tests on the centrifugal water pump twin."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = Engine()

    def test_a1_high_load_and_extreme_weather_raise_no_alert(self) -> None:
        for scen_name, seed in [
            ("normal_operation", 10),
            ("high_load_normal", 11),
            ("extreme_weather", 404),
        ]:
            df, truth = run_scenario(scen_name, hours=24, seed=seed)
            self.engine.reset()
            any_alert: list[bool] = []
            for i in range(0, len(df), 30):
                part = df.iloc[i : i + 30]
                snap = self.engine.ingest(part.to_dict("records"))
                any_alert.extend(
                    [any(c["alert"] for c in snap["components"].values())] * len(part)
                )
            metrics = detection(any_alert, truth["damage"] > 0.05)
            self.assertFalse(any(any_alert), f"{scen_name} raised unexpected alerts")
            self.assertEqual(metrics["false_alarms_per_day"], 0.0)

    def test_a2_progressive_degradation_and_causality(self) -> None:
        for fault, comp in [("cavitation", "impeller"), ("overheating", "motor")]:
            df, truth = generate_pump(
                hours=54, seed=210, fault=fault, onset_h=12, fail_h=52
            )
            self.engine.reset()
            indices: list[float] = []
            risks: list[float] = []
            for i in range(0, len(df), 30):
                snap = self.engine.ingest(df.iloc[i : i + 30].to_dict("records"))
                indices.append(snap["components"][comp]["index"])
                if i >= 1200:
                    fc = self.engine.forecast(comp)
                    if fc["risk_in_horizon"] is not None:
                        risks.append(fc["risk_in_horizon"])

            self.assertGreater(indices[-1], indices[0])
            self.assertGreater(indices[-1], 0.5)
            self.assertTrue(len(risks) > 0 and max(risks) > 0.3)
            self.assertEqual(self.engine.diagnose()["likely_source"], comp)

        # Causality: changing future data must not alter earlier outputs or forecast
        df_c, _ = generate_pump(hours=40, seed=211, fault="bearing_wear", onset_h=10, fail_h=38)
        changed = df_c.copy()
        changed.loc[1800:, ["vibration", "bearing_temp"]] += 25.0

        snap1 = _feed_engine(self.engine, df_c.iloc[:1800])
        fc1 = self.engine.forecast("bearing")
        snap2 = _feed_engine(self.engine, changed.iloc[:1800])
        fc2 = self.engine.forecast("bearing")
        self.assertEqual(snap1, snap2)
        self.assertEqual(fc1, fc2)

    def test_a3_whatif_levers_and_sanity_rules(self) -> None:
        # Healthy asset stays healthy with no changes
        df_h, _ = generate_pump(hours=12, seed=212, fault=None)
        snap_h = _feed_engine(self.engine, df_h)
        fc_h = self.engine.forecast("bearing")
        self.assertEqual(fc_h["status"], "no_trend")
        wi_h = self.engine.what_if("bearing", load_factor=1.0, ambient_delta=0.0)
        self.assertLessEqual(wi_h["modified"]["peak_index"], 0.1)

        # Degrading bearing at hour 40 before failure at hour 66
        df_d, _ = generate_pump(
            hours=40, seed=213, fault="bearing_wear", onset_h=14, fail_h=66
        )
        snap_d = _feed_engine(self.engine, df_d)
        before = self.engine.state.snapshot()
        rate = self.engine.forecast("bearing")["rate_per_h"]
        self.assertGreater(rate, 0.0)

        cmp = compare_scenarios(
            snap_d,
            component="bearing",
            rate_per_h=rate,
            baseline=self.engine.baseline,
            profile=self.engine.profile,
            scenarios={
                "no_change": {"load_factor": 1.0, "ambient_delta": 0.0},
                "load_increase": {"load_factor": 1.3},
                "temp_rise": {"ambient_delta": 12.0},
                "extra_damage": {"extra_damage": 0.25},
                "repair_at_12h": {"repair_at_h": 12},
            },
        )
        self.assertEqual(self.engine.state.snapshot(), before)

        base_path = cmp["baseline"]["index_path"]
        self.assertEqual(cmp["scenarios"]["no_change"]["index_path"], base_path)
        self.assertGreaterEqual(cmp["scenarios"]["load_increase"]["index_path"][-1], base_path[-1])
        self.assertGreaterEqual(cmp["scenarios"]["temp_rise"]["index_path"][-1], base_path[-1])
        self.assertGreaterEqual(cmp["scenarios"]["extra_damage"]["index_path"][0], base_path[0])
        self.assertLessEqual(cmp["scenarios"]["repair_at_12h"]["index_path"][-1], 0.05)


if __name__ == "__main__":
    unittest.main()
