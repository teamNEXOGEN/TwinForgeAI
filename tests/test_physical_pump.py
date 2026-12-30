"""Tests for physical centrifugal water pump SCADA ingestion, adaptation, 9-mode diagnosis, and drift."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge import Engine, load_profile
from twinforge.ingest import load_physical_pump_telemetry
from twinforge.simulate import PUMP_FAULT_MODES, generate_pump, run_scenario


class TestPhysicalPump(unittest.TestCase):
    def test_physical_scada_alias_units_load_inference_and_adaptation(self) -> None:
        profile = load_profile()
        df, _ = generate_pump(hours=12, seed=88, fault=None)

        # Simulate a real industrial SCADA export using aliases, US/imperial units, and no direct load tag
        scada = pd.DataFrame(
            {
                "datetime": df["timestamp"].astype(str),
                "t_amb": df["ambient_temp"] * 9.0 / 5.0 + 32.0,  # degF
                "rms_velocity": df["vibration"] / 25.4,  # in/s
                "de_bearing_temp": df["bearing_temp"] * 9.0 / 5.0 + 32.0,  # degF
                "winding_temp": df["motor_temp"] * 9.0 / 5.0 + 32.0,  # degF
                "inlet_pressure": df["suction_pressure"] / 0.06894757,  # psi
                "outlet_pressure": df["discharge_pressure"] / 0.06894757,  # psi
                "q_m3h": df["flow_rate"] / 0.2271247,  # gpm
                "speed_rpm": df["rpm"],
                "i_motor": df["motor_current"],
                "seal_leak": df["seal_leakage"],
            }
        )
        norm = load_physical_pump_telemetry(
            scada,
            profile=profile,
            source_units={
                "ambient_temp": "degF",
                "vibration": "in/s",
                "bearing_temp": "degF",
                "motor_temp": "degF",
                "suction_pressure": "psi",
                "discharge_pressure": "psi",
                "flow_rate": "gpm",
            },
        )
        self.assertIn("load", norm.columns)
        self.assertTrue(norm["load"].notna().all())
        self.assertLess((norm["load"] - df["load"]).abs().mean(), 0.08)

        eng = Engine(profile=profile)
        eng.adapt_to_asset(norm.iloc[:480])
        snap = eng.ingest(norm.iloc[480:].to_dict("records"))
        self.assertFalse(any(c["alert"] for c in snap["components"].values()))

    def test_sensor_drift_isolated_without_false_asset_alarm(self) -> None:
        eng = Engine()
        df, _ = run_scenario("sensor_drift", hours=48, seed=403)
        snap = {}
        for i in range(0, len(df), 30):
            snap = eng.ingest(df.iloc[i : i + 30].to_dict("records"))
        diag = eng.diagnose()
        self.assertEqual(diag["status"], "sensor_fault")
        self.assertIn("bearing_temp", diag["faulty_sensors"])
        self.assertFalse(snap["components"]["bearing"]["alert"])

    def test_all_nine_pump_failure_modes_are_detected(self) -> None:
        eng = Engine()
        for idx, mode in enumerate(PUMP_FAULT_MODES):
            df, _ = generate_pump(hours=40, seed=500 + idx, fault=mode, onset_h=8, fail_h=38)
            eng.reset()
            snap = {}
            for i in range(0, len(df), 60):
                snap = eng.ingest(df.iloc[i : i + 60].to_dict("records"))
            diag = eng.diagnose()
            self.assertEqual(diag["status"], "alert", f"Mode {mode} did not alert")
            self.assertTrue(any(c["alert"] for c in snap["components"].values()), f"No component alert for {mode}")


if __name__ == "__main__":
    unittest.main()
