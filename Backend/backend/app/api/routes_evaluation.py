from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query

from ..dependencies import get_engine
from ..schemas.metrics import RulVsTruth
from ..services.agent_service import ensure_aiml_src_on_path
from ..services.engine_service import EngineService

router = APIRouter(prefix="/evaluation", tags=["evaluation"])

_HISTORICAL_CACHE: dict[str, Any] | None = None


def _repo_root() -> Path:
    here = Path(__file__).resolve()
    for p in here.parents:
        if (p / "results").is_dir() and (p / "config").is_dir():
            return p
    return here.parents[3]


def _read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


@router.get("/rul-vs-truth", response_model=RulVsTruth, summary="Predicted RUL vs simulator ground truth (evaluation only)")
def rul_vs_truth(limit: int = Query(300, ge=1, le=5000), engine: EngineService = Depends(get_engine)):
    return engine.rul_vs_truth(limit)


@router.get("/benchmarks", summary="Held-out evaluation benchmarks across A1, A2, localization, robustness, and latency")
def benchmarks():
    root = _repo_root()
    res = root / "results"
    return {
        "a1_monitoring": _read_json(res / "metrics_a1_monitoring.json") or {},
        "a2_prediction": _read_json(res / "metrics_a2_prediction.json") or {},
        "localization": _read_json(res / "fault_localization_accuracy.json") or {},
        "latency": _read_json(res / "latency_benchmark.json") or {},
        "robustness": _read_json(res / "metrics_robustness.json") or {},
        "stress_report": (res / "stress_test_report.md").read_text(encoding="utf-8")
        if (res / "stress_test_report.md").is_file()
        else "",
    }


@router.get("/historical-replay", summary="Reconstruct historical failure telemetry and verify early-warning lead time")
def historical_replay():
    global _HISTORICAL_CACHE
    if _HISTORICAL_CACHE is not None:
        return _HISTORICAL_CACHE

    root = _repo_root()
    ensure_aiml_src_on_path()
    try:
        import numpy as np
        import pandas as pd
        from twinforge import Engine  # type: ignore
        from twinforge.profile import load_profile  # type: ignore
        from twinforge.simulate import run_scenario  # type: ignore
        from twinforge.twin import replay_historical_failure  # type: ignore

        replay_csv = root / "data" / "replay" / "scenario_historical_failure.csv"
        truth_csv = root / "data" / "truth" / "truth_historical_failure.csv"
        if replay_csv.is_file() and truth_csv.is_file():
            df = pd.read_csv(replay_csv)
            truth = pd.read_csv(truth_csv)
        else:
            df, truth = run_scenario("historical_failure_replay", hours=72, seed=501)

        profile = load_profile(root / "config" / "asset_profile.yaml")
        eng = Engine(profile=profile, models_dir=root / "models")
        for i in range(0, len(df), 30):
            eng.ingest(df.iloc[i : i + 30].to_dict("records"))

        fail_idx = int(np.argmax(truth["failed"].to_numpy())) if "failed" in truth.columns and truth["failed"].any() else len(df) - 1
        fail_ts = str(df["timestamp"].iloc[fail_idx])
        audit = replay_historical_failure(
            eng.state_history.to_list(),
            component="bearing",
            failure_timestamp=fail_ts,
            required_lead_time_h=float(eng.profile["maintenance"]["lead_time_h"]),
        )
        audit.pop("timeline", None)
        _HISTORICAL_CACHE = {"available": True, **audit}
        return _HISTORICAL_CACHE
    except Exception as exc:
        return {"available": False, "reason": str(exc)}
