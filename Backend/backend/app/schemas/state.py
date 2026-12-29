"""Twin state: what the dashboard renders every tick (REST /api/state and WebSocket frames)."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Status = Literal["normal", "warning", "critical"]
Quality = Literal["ok", "stuck", "dropout", "drift", "missing"]


class RulBand(BaseModel):
    p10: Optional[float] = None
    p50: Optional[float] = None
    p90: Optional[float] = None


class ComponentState(BaseModel):
    id: str
    name: str
    health: float = Field(..., ge=0, le=1)
    status: Status
    risk: float = Field(..., ge=0, le=1)
    role: Literal["primary", "secondary", "healthy"] = "healthy"
    role_reason: Optional[str] = None


class Diagnosis(BaseModel):
    component: Optional[str] = None
    failure_mode: str
    label: str
    confidence: float = Field(..., ge=0, le=1)
    sensor_fault: bool = False
    evidence: list[str] = []
    causal_chain: list[str] = []
    primary_components: list[str] = []
    secondary_components: list[str] = []
    primary_faults: list[dict[str, object]] = []


class Alert(BaseModel):
    id: str
    level: Literal["info", "warning", "critical", "muted"]
    message: str
    ts: int
    role: Literal["primary", "secondary", "sensor", "info"] = "primary"
    component: Optional[str] = None


class TripInfo(BaseModel):
    component: str
    reason: str
    tick: int
    ticks_since_trip: int = 0
    kind: Literal["trip", "shutdown"] = "trip"


class TwinState(BaseModel):
    ts: int
    tick: int
    scenario: str
    status: Status
    status_reason: Optional[str] = None
    health_score: float = Field(..., ge=0, le=1)
    health_index: Optional[float] = Field(None, ge=0, le=1)
    anomaly_score: float = Field(..., ge=0, le=1)
    risk: float = Field(..., ge=0, le=1)
    risk_24h: Optional[float] = Field(None, ge=0, le=1)
    rul_hours: RulBand
    rul_p25_h: Optional[float] = None
    rul_reason: Optional[str] = None
    rul_display_mode: Optional[str] = None
    rul_reliable: Optional[bool] = None
    out_of_envelope_score: Optional[float] = None
    rul_widening_factor: Optional[float] = None
    rul_rate_per_h: Optional[float] = None
    rul_envelope_breakdown: Optional[dict[str, object]] = None
    prior_rul: Optional[float] = None
    telemetry: dict[str, Optional[float]]
    expected: dict[str, float]
    quality: dict[str, Quality]
    components: list[ComponentState]
    diagnosis: Optional[Diagnosis] = None
    alerts: list[Alert] = []
    cycle_ms: float = 0.0
    playing: bool = True
    speed: float = 1.0
    pump_state: Literal["running", "tripped"] = "running"
    trip: Optional[TripInfo] = None
    expected_extra: dict[str, float] = {}
    quality_extra: dict[str, Quality] = {}
    episode: int = 1
    recommendation_hash: str = ""
    event_count: int = 0
    engine_mode: Literal["twinforge", "simulated", "fallback"] = "twinforge"
    is_fallback: bool = False
    forecaster_loaded: bool = False
    model_versions: dict[str, str] = {}
    twin_clock: str = ""
    twin_time: Optional[dict[str, float | str]] = None
    calibrated: bool = False
    calibration: Optional[dict[str, object]] = None
    outside_calibrated_envelope: bool = False
    envelope_warnings: list[str] = []


class GraphNode(BaseModel):
    id: str
    label: str


class GraphEdge(BaseModel):
    # "from" is a Python keyword; the JSON field is still "from"
    from_: str = Field(..., alias="from")
    to: str
    label: str

    model_config = {"populate_by_name": True}


class ComponentGraph(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class FailureMode(BaseModel):
    label: str
    component: str
    signature: list[str]
    extended: bool = False
