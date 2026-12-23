import pytest

from app.config import Settings, load_settings


def test_defaults_when_file_missing(tmp_path):
    s = load_settings(tmp_path / "nope.yaml", env={})
    assert s.port == 8000 and s.engine == "twinforge"


def test_explicit_fallback_and_allow_degraded_env(tmp_path):
    s = load_settings(tmp_path / "nope.yaml", env={"TWINFORGE_ENGINE": "fallback", "ALLOW_DEGRADED": "1"})
    assert s.engine == "fallback" and s.allow_degraded is True


def test_yaml_values_loaded(tmp_path):
    p = tmp_path / "c.yaml"; p.write_text("port: 9001\nseed: 7\nthresholds:\n  warning_risk: 0.2\n  critical_risk: 0.6\n")
    s = load_settings(p, env={})
    assert (s.port, s.seed, s.thresholds.warning_risk, s.thresholds.critical_risk) == (9001, 7, 0.2, 0.6)


def test_env_overrides_yaml_and_is_typed(tmp_path):
    p = tmp_path / "c.yaml"; p.write_text("port: 9001\n")
    s = load_settings(p, env={"TWINFORGE_PORT": "9100", "TWINFORGE_AUTOSTART": "false", "TWINFORGE_TICK_SECONDS": "0.5",
                              "TWINFORGE_CORS_ORIGINS": "http://a, http://b"})
    assert s.port == 9100 and s.autostart is False and s.tick_seconds == 0.5 and s.cors_origins == ["http://a", "http://b"]


def test_bad_values_give_clear_errors(tmp_path):
    p = tmp_path / "c.yaml"; p.write_text("port: [unclosed\n")
    with pytest.raises(ValueError, match="Invalid YAML"):
        load_settings(p, env={})
    with pytest.raises(ValueError):
        load_settings(tmp_path / "x.yaml", env={"TWINFORGE_AUTOSTART": "maybe"})
    p.write_text("- a list\n")
    with pytest.raises(ValueError, match="mapping"):
        load_settings(p, env={})


def test_unknown_engine_and_threshold_order_rejected():
    with pytest.raises(Exception):
        Settings(engine="magic")
    with pytest.raises(Exception):
        Settings(engine="simulated")
    with pytest.raises(Exception):
        Settings(thresholds={"warning_risk": 0.8, "critical_risk": 0.5})


def test_shipped_config_file_is_valid():
    s = load_settings(env={})
    assert s.thresholds.warning_risk == 0.30 and s.thresholds.critical_risk == 0.70
