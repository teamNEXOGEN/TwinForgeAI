"""Run every scenario through the engine (no server needed) and print a scorecard.
  python scripts/run_stress_scenarios.py [--seeds 5]   -> fails (exit 1) on any false alarm or missed fault."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.services.simulated_engine import SimulatedEngine  # noqa: E402

FAULTS = {"bearing_wear", "cavitation", "overheating", "seal_leakage"}
SCNS = ["normal_operation", "high_load_normal", *sorted(FAULTS), "sensor_stuck", "sensor_dropout", "sensor_drift"]

ap = argparse.ArgumentParser(); ap.add_argument("--seeds", type=int, default=5); a = ap.parse_args()
fail = 0
print(f"{'scenario':<18}{'seeds':>6}{'first warn (tick)':>20}{'reached critical':>18}{'result':>8}")
for scn in SCNS:
    warns, crit, ok = [], 0, True
    for seed in range(a.seeds):
        e = SimulatedEngine(seed=42 + seed); e.inject(scn)
        first, hit = None, False
        for _ in range(95):
            st = e.step()
            if first is None and st["status"] != "normal": first = st["tick"]
            hit |= st["status"] == "critical"
        if scn in FAULTS:
            ok &= first is not None and hit
        else:
            ok &= not hit  # healthy or sensor-only scenarios must never page maintenance as critical
        if first: warns.append(first)
        crit += hit
    fail += not ok
    print(f"{scn:<18}{a.seeds:>6}{(sum(warns) / len(warns) if warns else float('nan')):>20.1f}{crit:>15}/{a.seeds:<2}{'PASS' if ok else 'FAIL':>8}")
sys.exit(1 if fail else 0)
