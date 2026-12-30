"""Agent orchestration bridge connecting Backend to src/twinforge/agents."""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any


def ensure_aiml_src_on_path() -> Path | None:
    """Locate `<repo>/src` containing `twinforge` and add it to sys.path if needed."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "src"
        if (candidate / "twinforge" / "__init__.py").is_file():
            s = str(candidate)
            if s not in sys.path:
                sys.path.insert(0, s)
            return candidate
    return None


class AgentService:
    """Coordinates TwinForgeAI Diagnosis, Prediction, Simulation, and Maintenance agents."""

    def __init__(self) -> None:
        self.available = False
        self.orchestrator = None
        self.last_run: dict[str, Any] | None = None
        ensure_aiml_src_on_path()
        try:
            from twinforge.agents import (  # type: ignore
                DiagnosisAgent,
                MaintenanceAgent,
                Orchestrator,
                PredictionAgent,
                SimulationAgent,
            )

            self.orchestrator = Orchestrator(
                [
                    DiagnosisAgent(),
                    PredictionAgent(),
                    SimulationAgent(),
                    MaintenanceAgent(),
                ]
            )
            self.available = True
        except Exception:
            self.available = False

    def run_cycle(
        self,
        *,
        snapshot: dict[str, Any],
        diagnosis: dict[str, Any],
        forecast: dict[str, Any],
        recommendation: dict[str, Any] | None = None,
        whatif_result: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Run all four specialized agents over the latest twin cycle context."""
        if not self.available or self.orchestrator is None:
            return {"available": False}
        ctx = {
            "snapshot": snapshot,
            "diagnosis": diagnosis,
            "forecast": forecast,
            "recommendation": recommendation,
            "whatif": whatif_result,
        }
        out = self.orchestrator.run(ctx)
        self.last_run = {
            "available": True,
            "agents": [a.name for a in self.orchestrator.agents],
            "diagnosis_status": diagnosis.get("status", "normal"),
            "forecast_status": forecast.get("status", "no_trend"),
            "recommended_action": (recommendation or {}).get("action", "CONTINUE_OPERATION"),
            "outputs_keys": sorted(k for k in out.keys() if k not in ctx),
        }
        return out
