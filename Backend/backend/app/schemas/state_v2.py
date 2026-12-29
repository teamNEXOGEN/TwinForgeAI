"""Native v2 twin state schemas passing AI/ML engine outputs without aggregation or defaults."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class RulV2(BaseModel):
    p10: Optional[float] = Field(None, description="10th-percentile lower RUL bound in hours (null when not estimable)")
    p50: Optional[float] = Field(None, description="Median (50th-percentile) RUL estimate in hours (null when not estimable)")
    p90: Optional[float] = Field(None, description="90th-percentile upper RUL bound in hours (null when not estimable)")
    reason: Optional[str] = Field(None, description="Reason code: 'healthy', 'no_trend', 'degrading', 'not_reliable', 'beyond_training_range', or 'tripped'")
    display_mode: Optional[str] = Field(None, description="'no_trend', 'point', 'lower_bound', 'trend', or 'withheld'")
    reliable: Optional[bool] = Field(None, description="False when out-of-envelope score withholds unreliable RUL")
    out_of_envelope_score: Optional[float] = Field(None, description="Composite 4-axis OOD score (load, ambient, residual noise, horizon)")
    widening_factor: Optional[float] = Field(None, description="Validation-fitted interval widening multiplier (>= 1.0)")
    rate_per_h: Optional[float] = Field(None, description="Degradation index trend rate per hour")
    envelope_breakdown: Optional[dict[str, Any]] = Field(None, description="Per-axis out-of-envelope breakdown and driving factors")

    model_config = {
        "json_schema_extra": {
            "example": {"p10": 18.4, "p50": 24.5, "p90": 31.2, "reason": "degrading", "display_mode": "point", "reliable": True, "out_of_envelope_score": 0.08, "widening_factor": 1.0}
        }
    }


class ComponentStateV2(BaseModel):
    id: str
    health: float = Field(..., ge=0, le=100, description="Raw engine component health percentage [0..100]")
    index: float = Field(..., ge=0, description="Degradation index [0..1+] relative to functional limit")
    z: float = Field(..., description="Component anomaly score (z units)")
    alert: bool
    role: str = Field("healthy", description="'primary', 'secondary', or 'healthy'")
    role_reason: Optional[str] = Field(None, description="Dependency-graph / signed-signal explanation for alert role")
    data_quality: str = Field(..., description="'ok', 'reduced', or 'unknown'")
    rul: RulV2

    model_config = {
        "json_schema_extra": {
            "example": {
                "id": "bearing",
                "health": 71.2,
                "index": 0.288,
                "z": 5.42,
                "alert": True,
                "data_quality": "ok",
                "rul": {"p10": 18.4, "p50": 24.5, "p90": 31.2, "reason": "degrading"},
            }
        }
    }


class SignalStateV2(BaseModel):
    id: str
    measured: Optional[float] = None
    expected: Optional[float] = None
    residual: Optional[float] = None
    z: Optional[float] = None
    quality: str

    model_config = {
        "json_schema_extra": {
            "example": {
                "id": "vibration",
                "measured": 3.45,
                "expected": 1.82,
                "residual": 1.63,
                "z": 5.8,
                "quality": "ok",
            }
        }
    }


class DiagnosisCandidateV2(BaseModel):
    mode: str
    component: Optional[str] = None
    probability: Optional[float] = Field(None, ge=0, le=1)

    model_config = {
        "json_schema_extra": {
            "example": {"mode": "bearing_wear", "component": "bearing", "probability": 0.89}
        }
    }


class DiagnosisV2(BaseModel):
    top3: list[DiagnosisCandidateV2]
    verdict: str = Field(..., description="'asset' or 'sensor'")
    causal_path: list[str]
    primary_components: list[str] = []
    secondary_components: list[str] = []
    primary_faults: list[DiagnosisCandidateV2] = []
    faulty_sensors: list[str] = []
    reasons: list[str] = []

    model_config = {
        "json_schema_extra": {
            "example": {
                "top3": [
                    {"mode": "bearing_wear", "component": "bearing", "probability": 0.89},
                    {"mode": "shaft_misalignment", "component": "shaft", "probability": 0.08},
                    {"mode": "coupling_looseness", "component": "coupling", "probability": 0.02},
                ],
                "verdict": "asset",
                "causal_path": ["bearing"],
                "faulty_sensors": [],
                "reasons": ["likely affected component is 'bearing'"],
            }
        }
    }


class Risk24hV2(BaseModel):
    p: Optional[float] = Field(None, ge=0, le=1, description="24-hour failure probability when produced by forecaster")
    lo: Optional[float] = Field(None, ge=0, le=1, description="Lower risk interval bound if engine provides one")
    hi: Optional[float] = Field(None, ge=0, le=1, description="Upper risk interval bound if engine provides one")
    calibrated: bool = Field(..., description="True only when calibrated by fitted RiskCalibrator")

    model_config = {
        "json_schema_extra": {
            "example": {"p": 0.42, "lo": None, "hi": None, "calibrated": True}
        }
    }


class TwinTimeV2(BaseModel):
    iso: str
    hours: float

    model_config = {
        "json_schema_extra": {
            "example": {"iso": "2027-01-01T24:30:00+00:00", "hours": 4.5}
        }
    }


class TwinStateV2(BaseModel):
    schema_version: str = "2.0"
    asset_id: str
    tick: int
    scenario: str
    status: str
    status_reason: str
    pump_state: str = "running"
    trip: Optional[dict[str, Any]] = None
    twin_time: TwinTimeV2
    speed: float = 1.0
    playing: bool = True
    cycle_ms: float = 0.0
    context: dict[str, Optional[float]] = {}
    components: list[ComponentStateV2]
    signals: list[SignalStateV2]
    diagnosis: Optional[DiagnosisV2] = None
    risk_24h: Risk24hV2
    calibrated: bool = False
    calibration: Optional[dict[str, Any]] = None
    outside_calibrated_envelope: bool = False
    envelope_warnings: list[str] = []

    model_config = {
        "json_schema_extra": {
            "example": {
                "schema_version": "2.0",
                "asset_id": "centrifugal_pump_01",
                "tick": 32,
                "scenario": "bearing_wear",
                "status": "warning",
                "status_reason": "bearing_wear",
                "pump_state": "running",
                "trip": None,
                "twin_time": {"iso": "2027-01-02T12:00:00+00:00", "hours": 16.0},
                "speed": 1.0,
                "playing": True,
                "cycle_ms": 9.4,
                "context": {"load": 0.82, "ambient": 28.4},
                "components": [
                    {
                        "id": "bearing",
                        "health": 71.2,
                        "index": 0.288,
                        "z": 5.42,
                        "alert": True,
                        "data_quality": "ok",
                        "rul": {"p10": 18.4, "p50": 24.5, "p90": 31.2, "reason": "degrading"},
                    }
                ],
                "signals": [
                    {
                        "id": "vibration",
                        "measured": 3.45,
                        "expected": 1.82,
                        "residual": 1.63,
                        "z": 5.8,
                        "quality": "ok",
                    }
                ],
                "diagnosis": {
                    "top3": [{"mode": "bearing_wear", "component": "bearing", "probability": 0.89}],
                    "verdict": "asset",
                    "causal_path": ["bearing"],
                    "faulty_sensors": [],
                    "reasons": ["likely affected component is 'bearing'"],
                },
                "risk_24h": {"p": 0.42, "lo": None, "hi": None, "calibrated": True},
            }
        }
    }
