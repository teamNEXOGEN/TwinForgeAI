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


def _parse_stress_report(md: str) -> dict[str, Any]:
    """Parse results/stress_test_report.md S1-S7 rows into structured pass/fail badges."""
    tests: dict[str, dict[str, Any]] = {}
    for line in md.splitlines():
        line_s = line.strip()
        if not line_s.startswith("| S"):
            continue
        parts = [p.strip() for p in line_s.strip("|").split("|")]
        if len(parts) < 4:
            continue
        tid, desc, passed_str, details = parts[0], parts[1], parts[2], parts[3]
        tests[tid] = {
            "description": desc,
            "executed": True,
            "passed": passed_str.lower() in ("true", "pass", "passed", "yes"),
            "details": details,
        }
    passed_count = sum(1 for item in tests.values() if item["passed"])
    return {
        "total_required": len(tests) or 7,
        "executed": len(tests),
        "passed": passed_count,
        "all_passed": bool(tests) and passed_count == len(tests),
        "tests": tests,
    }


def _assemble_benchmark_payload(root: Path) -> dict[str, Any]:
    res = root / "results"
    stress_md = (
        (res / "stress_test_report.md").read_text(encoding="utf-8")
        if (res / "stress_test_report.md").is_file()
        else ""
    )
    json_files = {
        "a1_monitoring": "metrics_a1_monitoring.json",
        "a2_prediction": "metrics_a2_prediction.json",
        "a3_whatif": "metrics_a3_whatif.json",
        "diagnosis_calibration": "metrics_diagnosis_calibration.json",
        "live_metrics": "live_metrics.json",
        "localization": "fault_localization_accuracy.json",
        "latency": "latency_benchmark.json",
        "robustness": "metrics_robustness.json",
        "ood_evaluation": "metrics_ood.json",
        "public_bearing": "metrics_public_bearing.json",
        "state_estimation": "metrics_state_estimation.json",
        "whatif_consistency": "metrics_whatif_consistency.json",
        "policy_50plus": "metrics_policy_50plus.json",
    }
    payload: dict[str, Any] = {}
    files_loaded: dict[str, bool] = {}
    for key, fname in json_files.items():
        p = res / fname
        data = _read_json(p)
        files_loaded[fname] = data is not None
        payload[key] = data if data is not None else {}

    payload["stress_tests"] = _parse_stress_report(stress_md) if stress_md else {"tests": {}, "total_required": 7, "passed": 0}
    payload["stress_report"] = stress_md
    payload["files_loaded"] = files_loaded
    payload["ground_truth_label"] = "GROUND TRUTH (Offline Held-Out Evaluation — seeds 201..210)"
    return payload


@router.get("/benchmark", summary="Offline evaluation results loaded from results/*.json artifacts")
def benchmark():
    return _assemble_benchmark_payload(_repo_root())


@router.get("/benchmarks", summary="Held-out evaluation benchmarks across A1, A2, A3, calibration, localization, robustness, and latency")
def benchmarks():
    return _assemble_benchmark_payload(_repo_root())


@router.get("/live", summary="Live per-episode evaluation metrics, reliability calibration, confusion matrix, and ingest-to-WS latency percentiles")
def live_evaluation(engine: EngineService = Depends(get_engine)):
    return engine.live_evaluation()


@router.get("/historical-replay", summary="Reconstruct historical failure telemetry and verify early-warning lead time")
def historical_replay():
    global _HISTORICAL_CACHE
    if _HISTORICAL_CACHE is not None:
        return _HISTORICAL_CACHE

    root = _repo_root()
    cache_path = root / "results" / "historical_failure_audit.json"
    cached_disk = _read_json(cache_path)
    if isinstance(cached_disk, dict) and cached_disk.get("available"):
        _HISTORICAL_CACHE = cached_disk
        return _HISTORICAL_CACHE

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
        eng = Engine(profile=profile, models_dir=root / "models", db=":memory:")
        for i in range(0, len(df), 120):
            eng.ingest(df.iloc[i : i + 120].to_dict("records"))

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
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(_HISTORICAL_CACHE, indent=2), encoding="utf-8")
        except Exception:
            pass
        return _HISTORICAL_CACHE
    except Exception as exc:
        return {"available": False, "reason": str(exc)}


@router.get("/training-report", summary="RidgeCV baseline per-signal validation R² and model transparency metadata")
def training_report():
    root = _repo_root()
    data = _read_json(root / "models" / "training_report.json") or {}
    return {
        "available": bool(data),
        "report": data,
        "suction_pressure_note": (
            "Suction pressure operates within a tight healthy band (~1.8±0.03 bar) relative to sensor noise (±0.03 bar), "
            "resulting in lower R² (~0.53) despite ultra-low physical MAE (0.024 bar)."
        ),
    }


@router.post("/stress-tests", summary="Run AI/ML Stress Tests S1–S7 live against TwinForge Engine")
def run_stress_tests():
    root = _repo_root()
    ensure_aiml_src_on_path()
    try:
        import numpy as np
        from twinforge import Engine  # type: ignore
        from twinforge.evaluate import evaluate_stress_tests  # type: ignore
        from twinforge.preprocess import validate  # type: ignore
        from twinforge.simulate import generate_pump, run_scenario  # type: ignore

        eng = Engine(profile=None, models_dir=root / "models", db=":memory:")
        results: dict[str, dict[str, Any]] = {}

        def _feed(df, chunk: int = 30) -> dict[str, Any]:
            eng.reset()
            snap: dict[str, Any] = {}
            for i in range(0, len(df), chunk):
                snap = eng.ingest(df.iloc[i : i + chunk].to_dict("records"))
            return snap

        # S1: Sudden offset on bearing
        df_s1, _ = run_scenario("sudden_fault", hours=36, seed=301)
        snap_s1 = _feed(df_s1)
        results["S1"] = {"passed": bool(snap_s1["components"]["bearing"]["alert"]), "details": f"bearing alert={snap_s1['components']['bearing']['alert']}"}

        # S2: Gradual degradation -> RUL drops before failure
        df_s2, _ = generate_pump(hours=60, seed=302, fault="bearing_wear", onset_h=12, fail_h=58)
        _feed(df_s2.iloc[:2400])
        fc_early = eng.forecast("bearing")
        for i in range(2400, 3000, 30):
            snap_s2 = eng.ingest(df_s2.iloc[i : i + 30].to_dict("records"))
        fc_late = eng.forecast("bearing")
        results["S2"] = {
            "passed": snap_s2["components"]["bearing"]["index"] > 0.15 and fc_early["status"] == "degrading" and fc_late["status"] == "degrading" and fc_late["rul_h"] < fc_early["rul_h"],
            "details": f"rul_40h={fc_early['rul_h']:.1f}h -> rul_50h={fc_late['rul_h']:.1f}h",
        }

        # S3: Sensor lost -> unknown and CHECK_SENSORS
        df_s3, _ = generate_pump(hours=6, seed=303)
        df_s3.loc[200:, ["vibration", "bearing_temp"]] = np.nan
        snap_s3 = _feed(df_s3)
        adv_s3 = eng.advise("bearing")
        results["S3"] = {
            "passed": snap_s3["components"]["bearing"]["data_quality"] == "unknown" and adv_s3["action"] == "CHECK_SENSORS",
            "details": f"quality={snap_s3['components']['bearing']['data_quality']}, action={adv_s3['action']}",
        }

        # S4: Heavy load, healthy -> no alert
        df_s4, _ = run_scenario("high_load_normal", hours=24, seed=304)
        snap_s4 = _feed(df_s4)
        results["S4"] = {
            "passed": not any(c["alert"] for c in snap_s4["components"].values()),
            "details": f"alerts={[k for k, v in snap_s4['components'].items() if v['alert']]}",
        }

        # S5: Stuck and out-of-range flagged
        df_s5, _ = generate_pump(hours=2, seed=305)
        df_s5.loc[40:60, "vibration"] = 2.5
        df_s5.loc[80, "bearing_temp"] = 999.0
        _, flags_s5 = validate(df_s5, eng.profile)
        results["S5"] = {
            "passed": flags_s5.loc[55, "vibration"] == "stuck" and flags_s5.loc[80, "bearing_temp"] == "out_of_range",
            "details": f"vib={flags_s5.loc[55, 'vibration']}, temp={flags_s5.loc[80, 'bearing_temp']}",
        }

        # S6: Old timestamps rejected
        df_s6, _ = generate_pump(hours=1, seed=306)
        _feed(df_s6)
        rejected = False
        try:
            eng.ingest(df_s6.to_dict("records"))
        except ValueError:
            rejected = True
        results["S6"] = {"passed": rejected, "details": f"old_timestamp_rejected={rejected}"}

        # S7: Extreme ambient & load what-if
        df_s7, _ = generate_pump(hours=40, seed=307, fault="bearing_wear", onset_h=10, fail_h=60, load_mean=1.15, load_amp=0.10)
        _feed(df_s7)
        res_s7 = eng.what_if("bearing", load_factor=1.5, ambient_delta=15.0)
        results["S7"] = {
            "passed": bool(res_s7["modified"]["extrapolating"]) and res_s7["modified"]["peak_index"] >= res_s7["baseline"]["peak_index"],
            "details": f"load={res_s7['modified']['load']}, extrapolating={res_s7['modified']['extrapolating']}",
        }

        return {"available": True, **evaluate_stress_tests(results)}
    except Exception as exc:
        return {"available": False, "reason": str(exc)}
