from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends

from ..core.errors import ValidationFailure
from ..dependencies import get_replay, require_operator
from ..schemas.scenario import ReplayStatus, SpeedRequest
from ..services.replay_service import ReplayService
from ..services.twinforge_adapter import ensure_aiml_src_on_path

router = APIRouter(prefix="/replay", tags=["replay"])

_HISTORICAL_REPLAY_CATALOG: list[dict[str, Any]] = [
    {
        "id": "historical_failure_replay",
        "label": "Historical Bearing Failure (72h)",
        "component": "bearing",
        "scenario": "historical_failure_replay",
        "replay_file": "scenario_historical_failure.csv",
        "truth_file": "truth_historical_failure.csv",
        "description": "Recorded 72h bearing wear progression leading to functional limit breach.",
    },
    {
        "id": "bearing_wear",
        "label": "Bearing Wear Progression (72h)",
        "component": "bearing",
        "scenario": "bearing_wear",
        "replay_file": "scenario_bearing_wear.csv",
        "truth_file": "truth_bearing_wear.csv",
        "description": "Progressive rolling-element bearing degradation with thermal & vibration rise.",
    },
    {
        "id": "cavitation",
        "label": "Impeller Cavitation Sequence (72h)",
        "component": "impeller",
        "scenario": "cavitation",
        "replay_file": "scenario_cavitation.csv",
        "truth_file": "truth_cavitation.csv",
        "description": "Suction pressure collapse driving impeller cavitation & head destabilization.",
    },
    {
        "id": "overheating",
        "label": "Motor Overheating Sequence (72h)",
        "component": "motor",
        "scenario": "overheating",
        "replay_file": "scenario_overheating.csv",
        "truth_file": "truth_overheating.csv",
        "description": "Drive motor stator winding overheat under load-driven thermal escalation.",
    },
    {
        "id": "seal_leakage",
        "label": "Mechanical Seal Leakage (72h)",
        "component": "mechanical_seal",
        "scenario": "seal_leakage",
        "replay_file": "scenario_seal_leakage.csv",
        "truth_file": "truth_seal_leakage.csv",
        "description": "Gradual mechanical seal face wear with rising leakage mL/min and head loss.",
    },
    {
        "id": "multi_fault",
        "label": "Concurrent Bearing + Overheat (48h)",
        "component": "bearing",
        "scenario": "multi_fault",
        "replay_file": "scenario_multi_fault.csv",
        "truth_file": "truth_multi_fault.csv",
        "description": "Simultaneous bearing wear and motor overheating stress episode.",
    },
    {
        "id": "sudden_fault",
        "label": "Sudden Step Bearing Fault (48h)",
        "component": "bearing",
        "scenario": "sudden_fault",
        "replay_file": "scenario_sudden_fault.csv",
        "truth_file": "truth_sudden_fault.csv",
        "description": "Sharp step impact on bearing vibration followed by sustained drift.",
    },
]
_HISTORICAL_REPLAY_CACHE: dict[str, dict[str, Any]] = {}


def _repo_root() -> Path:
    here = Path(__file__).resolve()
    for p in here.parents:
        if (p / "config").is_dir() and (p / "data").is_dir():
            return p
    return here.parents[min(3, len(here.parents) - 1)]


def _parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))


def _compute_historical_replay(failure_id: str) -> dict[str, Any]:
    if failure_id in _HISTORICAL_REPLAY_CACHE:
        return _HISTORICAL_REPLAY_CACHE[failure_id]

    spec = next((item for item in _HISTORICAL_REPLAY_CATALOG if item["id"] == failure_id), None)
    if spec is None:
        valid = [item["id"] for item in _HISTORICAL_REPLAY_CATALOG]
        raise ValidationFailure(f"Unknown historical failure '{failure_id}'. Valid IDs: {valid}")

    ensure_aiml_src_on_path()
    import numpy as np
    import pandas as pd
    from twinforge import Engine  # type: ignore
    from twinforge.ingest import strip_truth_columns  # type: ignore
    from twinforge.profile import load_profile  # type: ignore
    from twinforge.simulate import run_scenario  # type: ignore
    from twinforge.twin import replay_historical_failure  # type: ignore

    root = _repo_root()
    replay_csv = root / "data" / "replay" / spec["replay_file"]
    truth_csv = root / "data" / "truth" / spec["truth_file"]

    if replay_csv.is_file() and truth_csv.is_file():
        df_raw = pd.read_csv(replay_csv)
        # Strict non-leakage: strip any truth columns before telemetry touches the predictor
        df_telemetry = strip_truth_columns(df_raw)
        truth_df = pd.read_csv(truth_csv)
    else:
        df_telemetry, truth_df = run_scenario(spec["scenario"], hours=72, seed=501)
        df_telemetry = strip_truth_columns(df_telemetry)

    # Predictor replays strictly telemetry measurements — truth_df never enters Engine
    profile = load_profile(root / "config" / "asset_profile.yaml")
    eng = Engine(profile=profile, models_dir=root / "models", db=":memory:")
    for i in range(0, len(df_telemetry), 30):
        eng.ingest(df_telemetry.iloc[i : i + 30].to_dict("records"))

    fail_idx = (
        int(np.argmax(truth_df["failed"].to_numpy()))
        if "failed" in truth_df.columns and bool(truth_df["failed"].any())
        else len(df_telemetry) - 1
    )
    fail_ts_raw = str(df_telemetry["timestamp"].iloc[fail_idx])
    fail_dt = _parse_iso(fail_ts_raw)
    start_dt = _parse_iso(str(df_telemetry["timestamp"].iloc[0]))

    audit = replay_historical_failure(
        eng.state_history.to_list(),
        component=spec["component"],
        failure_timestamp=fail_ts_raw,
        required_lead_time_h=float(eng.profile["maintenance"]["lead_time_h"]),
    )

    # Map truth overlay strictly AFTER predictor completes (evaluation-only overlay)
    truth_by_ts: dict[str, dict[str, Any]] = {}
    if "timestamp" in truth_df.columns:
        for row in truth_df.to_dict("records"):
            key = _parse_iso(str(row["timestamp"])).isoformat()
            truth_by_ts[key] = row

    earliest_iso = _parse_iso(audit["earliest_warning_timestamp"]).isoformat() if audit.get("earliest_warning_timestamp") else None
    thresh_iso = _parse_iso(audit["threshold_alarm_timestamp"]).isoformat() if audit.get("threshold_alarm_timestamp") else None

    points: list[dict[str, Any]] = []
    nearest_fail_idx = None
    best_fail_diff = float("inf")
    for idx, item in enumerate(audit.get("timeline", [])):
        ts_dt = _parse_iso(item["timestamp"])
        ts_iso = ts_dt.isoformat()
        hours_elapsed = round((ts_dt - start_dt).total_seconds() / 3600.0, 2)
        truth_row = truth_by_ts.get(ts_iso, {})
        truth_damage = truth_row.get("damage")
        truth_failed = bool(truth_row.get("failed", ts_dt >= fail_dt))
        truth_rul_h = round(max(0.0, (fail_dt - ts_dt).total_seconds() / 3600.0), 2)

        fail_diff = abs((ts_dt - fail_dt).total_seconds())
        if fail_diff < best_fail_diff:
            best_fail_diff = fail_diff
            nearest_fail_idx = idx

        status = "normal"
        if item.get("alert") or item.get("threshold_alarm") or float(item.get("health", 100.0)) < 75.0:
            status = "warning"
        if float(item.get("health", 100.0)) < 45.0 or truth_failed:
            status = "critical"

        points.append(
            {
                "index": idx,
                "tick": idx + 1,
                "timestamp": item["timestamp"],
                "hours_since_start": hours_elapsed,
                "health": round(float(item.get("health", 100.0)), 2),
                "degradation_index": round(float(item.get("index", 0.0)), 4),
                "alert": bool(item.get("alert", False)),
                "threshold_alarm": bool(item.get("threshold_alarm", False)),
                "earliest_warning": bool(earliest_iso is not None and ts_iso == earliest_iso),
                "first_threshold_alarm": bool(thresh_iso is not None and ts_iso == thresh_iso),
                "failure_point": False,
                "status": status,
                "signals": item.get("signals", {}),
                "truth_damage": round(float(truth_damage), 4) if truth_damage is not None else None,
                "truth_failed": truth_failed,
                "truth_rul_hours": truth_rul_h,
            }
        )

    if nearest_fail_idx is not None and 0 <= nearest_fail_idx < len(points):
        points[nearest_fail_idx]["failure_point"] = True

    result = {
        "available": True,
        "id": spec["id"],
        "label": spec["label"],
        "component": spec["component"],
        "description": spec["description"],
        "failure_timestamp": fail_ts_raw,
        "earliest_warning_timestamp": audit.get("earliest_warning_timestamp"),
        "first_alert_timestamp": audit.get("first_alert_timestamp"),
        "first_degradation_timestamp": audit.get("first_degradation_timestamp"),
        "threshold_alarm_timestamp": audit.get("threshold_alarm_timestamp"),
        "threshold_alarm_signal": audit.get("threshold_alarm_signal"),
        "threshold_alarm_value": audit.get("threshold_alarm_value"),
        "threshold_alarm_limit": audit.get("threshold_alarm_limit"),
        "warning_lead_time_h": audit.get("warning_lead_time_h"),
        "threshold_lead_time_h": audit.get("threshold_lead_time_h"),
        "earlier_than_threshold_h": audit.get("earlier_than_threshold_h"),
        "warned_earlier_callout": audit.get("warned_earlier_callout"),
        "warned_earlier": bool(audit.get("warned_earlier", False)),
        "actionable_before_lead_time": bool(audit.get("actionable_before_lead_time", False)),
        "required_lead_time_h": audit.get("required_lead_time_h"),
        "points": points,
    }
    _HISTORICAL_REPLAY_CACHE[failure_id] = result
    return result


@router.get("/status", response_model=ReplayStatus, summary="Playback status")
def status(replay: ReplayService = Depends(get_replay)):
    return replay.status()


@router.get("/historical", summary="List historical failures available for end-to-end replay")
def list_historical_failures():
    root = _repo_root()
    return [
        {
            "id": item["id"],
            "label": item["label"],
            "component": item["component"],
            "description": item["description"],
            "available": (root / "data" / "replay" / item["replay_file"]).is_file(),
        }
        for item in _HISTORICAL_REPLAY_CATALOG
    ]


@router.get("/historical/{failure_id}", summary="Replay a historical failure through predictor (no truth) and return truth overlay")
async def get_historical_failure_replay(failure_id: str):
    return await asyncio.to_thread(_compute_historical_replay, failure_id)


@router.post("/{action}", summary="Playback control: play, pause, speed, reset, step (requires operator or judge token)")
async def control(
    action: Literal["play", "pause", "speed", "reset", "step"],
    body: Optional[SpeedRequest] = None,
    replay: ReplayService = Depends(get_replay),
    _role: str = Depends(require_operator),
):
    if action == "play":
        return await replay.play()
    if action == "pause":
        return await replay.pause()
    if action == "speed":
        return await replay.set_speed(body.speed if body else None)
    if action == "reset":
        return await replay.reset()
    n = int(body.speed) if body and body.speed is not None else 1  # for "step", `speed` carries the tick count
    if n < 1:
        raise ValidationFailure("step count must be >= 1")
    return await replay.step(n)
