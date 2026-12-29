SENSORS = {"vibration_mm_s", "bearing_temp_c", "motor_current_a", "discharge_pressure_bar", "suction_pressure_bar", "flow_m3h"}


def test_state_has_the_contract_fields(client):
    s = client.get("/api/state").json()
    for key in ("ts", "tick", "scenario", "status", "health_score", "anomaly_score", "risk", "rul_hours", "telemetry",
                "expected", "quality", "components", "diagnosis", "alerts", "playing", "speed"):
        assert key in s
    assert SENSORS <= set(s["telemetry"]) and {"load_pct", "ambient_temp_c", "speed_rpm"} <= set(s["telemetry"])
    assert set(s["expected"]) == SENSORS and set(s["quality"]) == SENSORS


def test_state_values_are_in_range(client, helpers):
    helpers.step(client, 30)
    s = client.get("/api/state").json()
    for k in ("health_score", "anomaly_score", "risk"):
        assert 0 <= s[k] <= 1
    assert s["rul_hours"] == {"p10": None, "p50": None, "p90": None}
    assert s["rul_reason"] in ("healthy", "no_trend")
    assert s["status"] in ("normal", "warning", "critical")


def test_starts_in_normal_operation(client):
    s = client.get("/api/state").json()
    assert s["scenario"] == "normal_operation" and s["status"] == "normal" and s["diagnosis"] is None


def test_state_reports_paused_when_autostart_false(client):
    assert client.get("/api/state").json()["playing"] is False
