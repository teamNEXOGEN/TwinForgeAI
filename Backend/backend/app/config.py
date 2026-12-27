"""Settings: YAML file (config/backend_settings.yaml) + TWINFORGE_* environment overrides."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import yaml
from pydantic import BaseModel, Field, field_validator

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "config" / "backend_settings.yaml"


class Thresholds(BaseModel):
    warning_risk: float = Field(0.30, ge=0, le=1)
    critical_risk: float = Field(0.70, ge=0, le=1)

    @field_validator("critical_risk")
    @classmethod
    def _ordered(cls, v: float, info):  # critical must be above warning
        warn = info.data.get("warning_risk", 0.0)
        if v <= warn:
            raise ValueError("critical_risk must be greater than warning_risk")
        return v


class Costs(BaseModel):
    planned_maintenance_usd: float = Field(4200, ge=0)
    planned_downtime_hours: float = Field(6, ge=0)
    failure_usd: float = Field(18000, ge=0)
    failure_downtime_hours: float = Field(48, ge=0)
    safety_margin_h: float = Field(4.0, ge=0)


class Settings(BaseModel):
    app_name: str = "TwinForgeAI API"
    version: str = "0.1.0"
    host: str = "0.0.0.0"
    port: int = Field(8000, ge=1, le=65535)
    log_level: str = "INFO"
    engine: str = Field("twinforge", pattern="^(twinforge|fallback)$")
    models_dir: Optional[str] = None
    allow_degraded: bool = False
    seed: int = 42
    autostart: bool = True
    tick_seconds: float = Field(1.0, gt=0)
    samples_per_tick: int = Field(30, ge=1, le=240)
    default_speed: float = Field(1.0, gt=0)
    min_speed: float = Field(0.25, gt=0)
    max_speed: float = Field(10.0, gt=0)
    history_size: int = Field(600, ge=10)
    db_path: str = "data/twinforge.db"
    persist_every_tick: bool = True
    db_batch_size: int = Field(32, ge=1)
    db_flush_interval_s: float = Field(0.05, gt=0)
    cors_origins: list[str] = Field(default_factory=list)
    lan_host: str = ""
    viewer_token: str = ""
    operator_token: str = "twinforge-operator-dev"
    judge_token: str = "twinforge-judge-dev"
    session_idle_timeout_s: float = Field(900.0, gt=0)
    max_sessions: int = Field(32, ge=1)
    stale_after_ms: int = Field(5000, ge=100)
    thresholds: Thresholds = Thresholds()
    costs: Costs = Costs()

    @property
    def db_file(self) -> Path:
        if self.db_path == ":memory:":
            return Path(":memory:")
        p = Path(self.db_path)
        return p if p.is_absolute() else REPO_ROOT / p


_BOOL = {"1": True, "true": True, "yes": True, "on": True, "0": False, "false": False, "no": False, "off": False}


def _coerce(raw: str, current: Any) -> Any:
    if isinstance(current, bool):
        if raw.lower() not in _BOOL:
            raise ValueError(f"cannot read {raw!r} as a boolean")
        return _BOOL[raw.lower()]
    if isinstance(current, int):
        return int(raw)
    if isinstance(current, float):
        return float(raw)
    if isinstance(current, list):
        return [x.strip() for x in raw.split(",") if x.strip()]
    return raw


def load_settings(path: str | os.PathLike | None = None, env: dict[str, str] | None = None) -> Settings:
    """Load settings. A missing file is fine (defaults); a malformed one is a clear error."""
    env = os.environ if env is None else env
    cfg_path = Path(path or env.get("TWINFORGE_CONFIG") or DEFAULT_CONFIG)
    data: dict[str, Any] = {}
    if cfg_path.exists():
        try:
            data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise ValueError(f"Invalid YAML in {cfg_path}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"{cfg_path} must contain a YAML mapping")
    base = Settings(**data)
    for name in Settings.model_fields:
        key = f"TWINFORGE_{name.upper()}"
        if key in env and name not in ("thresholds", "costs"):
            data[name] = _coerce(env[key], getattr(base, name))
    if "ALLOW_DEGRADED" in env and "TWINFORGE_ALLOW_DEGRADED" not in env:
        data["allow_degraded"] = _coerce(env["ALLOW_DEGRADED"], False)
    if "CORS_ORIGINS" in env and "TWINFORGE_CORS_ORIGINS" not in env:
        data["cors_origins"] = _coerce(env["CORS_ORIGINS"], base.cors_origins)
    if "LAN_HOST" in env and "TWINFORGE_LAN_HOST" not in env:
        data["lan_host"] = env["LAN_HOST"].strip()
    for role_key, field_name in (
        ("VIEWER_TOKEN", "viewer_token"),
        ("OPERATOR_TOKEN", "operator_token"),
        ("JUDGE_TOKEN", "judge_token"),
    ):
        if role_key in env and f"TWINFORGE_{role_key}" not in env:
            data[field_name] = env[role_key].strip()
    if "TWINFORGE_TOKENS" in env:
        for pair in env["TWINFORGE_TOKENS"].split(","):
            if "=" in pair:
                r_k, t_v = pair.split("=", 1)
                r_clean = r_k.strip().lower()
                if r_clean in ("viewer", "operator", "judge"):
                    data[f"{r_clean}_token"] = t_v.strip()

    settings = Settings(**data)
    if settings.lan_host:
        lan = settings.lan_host.strip().rstrip("/")
        origins = list(settings.cors_origins)
        candidates = (
            [lan]
            if lan.startswith(("http://", "https://"))
            else [f"http://{lan}:5173", f"https://{lan}:5173", f"http://{lan}:3000", f"http://{lan}:8000", f"http://{lan}"]
        )
        for origin in candidates:
            if origin not in origins:
                origins.append(origin)
        settings = settings.model_copy(update={"cors_origins": origins})
    return settings


@lru_cache
def get_cached_settings() -> Settings:
    return load_settings()
