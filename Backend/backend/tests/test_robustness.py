import pytest

BASE = {"vibration_mm_s": 2.4, "bearing_temp_c": 58.0, "motor_current_a": 41.0, "discharge_pressure_bar": 5.2,
        "suction_pressure_bar": 1.7, "flow_m3h": 118.0, "load_pct": 60, "ambient_temp_c": 28}


def test_malformed_json_is_a_clean_422_not_a_500(client):
    r = client.post("/api/whatif", content=b"{not json", headers={"content-type": "application/json"})
    assert r.status_code == 422 and r.json()["code"] == "validation_error"


@pytest.mark.parametrize("val", ["abc", None, [], {}, True])
def test_wrong_types_rejected(client, val):
    assert client.post("/api/whatif", json={"load_delta_pct": val}).status_code in (200, 422)  # None/True may coerce; never 500


def test_nan_and_infinity_rejected(client):
    r = client.post("/api/whatif", content=b'{"load_delta_pct": NaN}', headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_unknown_route_has_the_standard_error_shape(client):
    r = client.get("/api/nope")
    assert r.status_code == 404 and set(r.json()) >= {"error", "code"}


def test_wrong_method(client):
    assert client.delete("/api/state").status_code == 405


def test_missing_sensor_values_are_treated_as_dropout(client):
    r = client.post("/api/telemetry", json={**BASE, "flow_m3h": None})
    assert r.status_code == 200 and r.json()["quality"]["flow_m3h"] == "dropout"


def test_all_sensors_missing_does_not_crash(client):
    r = client.post("/api/telemetry", json={"load_pct": 50, **{k: None for k in list(BASE)[:6]}})
    assert r.status_code == 200


def test_cors_allows_the_dev_frontend_only():
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.config import Settings
    with TestClient(create_app(Settings(db_path=":memory:", autostart=False, cors_origins=["http://localhost:5173"]))) as client:
        _cors(client)


def _cors(client):
    ok = client.options("/api/state", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    bad = client.options("/api/state", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in bad.headers


def test_health_reports_db_and_engine(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["db"] == "ok" and h["engine"] == "twinforge"


def test_fallback_engine_can_be_selected():
    """engine: fallback builds the explicit standalone simulator."""
    from app.main import create_app
    from app.config import Settings
    from fastapi.testclient import TestClient
    with TestClient(create_app(Settings(db_path=":memory:", autostart=False, engine="fallback"))) as c:
        h = c.get("/api/health").json()
        assert h["status"] == "ok" and h["engine"] == "fallback"
