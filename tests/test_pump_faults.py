"""Tests verifying each pump failure mode moves the expected physical signals."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from twinforge.simulate import generate_pump


class TestPumpFaults(unittest.TestCase):
    def test_each_failure_mode_shifts_expected_signals(self) -> None:
        df_h, _ = generate_pump(hours=48, seed=11, fault=None)
        cases = [
            ("bearing_wear", ["vibration", "bearing_temp"], []),
            ("cavitation", ["vibration"], ["suction_pressure", "flow_rate", "discharge_pressure"]),
            ("overheating", ["motor_temp", "motor_current"], []),
            ("seal_leakage", ["seal_leakage"], ["discharge_pressure", "flow_rate"]),
        ]
        for mode, pos_cols, neg_cols in cases:
            df_f, _ = generate_pump(hours=48, seed=11, fault=mode, onset_h=12, fail_h=44)
            for col in pos_cols:
                self.assertGreater(
                    df_f[col].iloc[-100:].mean(),
                    df_h[col].iloc[-100:].mean(),
                    f"{mode}: expected {col} to rise",
                )
            for col in neg_cols:
                self.assertLess(
                    df_f[col].iloc[-100:].mean(),
                    df_h[col].iloc[-100:].mean(),
                    f"{mode}: expected {col} to fall",
                )


if __name__ == "__main__":
    unittest.main()
