"""Tests for TwinForgeAI multi-agent orchestrator and specialist agents."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tests.conftest import make_engine
from twinforge.agents import (
    DiagnosisAgent,
    MaintenanceAgent,
    Orchestrator,
    PredictionAgent,
    SimulationAgent,
)
from twinforge.simulate import generate_pump


class TestAgents(unittest.TestCase):
    def test_orchestrator_runs_all_four_agents(self) -> None:
        eng = make_engine()
        df, _ = generate_pump(hours=36, seed=15, fault="bearing_wear", onset_h=10, fail_h=50)
        for i in range(0, len(df), 30):
            snap = eng.ingest(df.iloc[i : i + 30].to_dict("records"))

        orch = Orchestrator([
            DiagnosisAgent(),
            PredictionAgent(),
            SimulationAgent(),
            MaintenanceAgent(),
        ])
        out = orch.run({
            "profile": eng.profile,
            "snapshot": snap,
            "baseline": eng.baseline,
            "component": "bearing",
            "active_components": [k for k, v in snap["components"].items() if v["alert"]],
            "signed_z": eng.latest_signed_z,
            "quality_flags": eng.latest_flags,
            "index_series": eng.index["bearing"],
            "changes": {"load_factor": 1.3},
        })
        self.assertEqual(out["diagnosis"]["result"]["likely_failure_mode"], "bearing_wear")
        self.assertEqual(out["prediction"]["result"]["status"], "degrading")
        self.assertGreaterEqual(out["simulation"]["result"]["peak_index"], snap["components"]["bearing"]["index"])
        self.assertNotEqual(out["maintenance"]["result"]["action"], "CONTINUE_OPERATION")


if __name__ == "__main__":
    unittest.main()
