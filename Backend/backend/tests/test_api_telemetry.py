import pytest

READING = {"vibration_mm_s": 2.4, "bearing_temp_c": 58.0, "motor_current_a": 41.0, "discharge_pressure_bar": 5.2,
           "suction_pressure_bar": 1.7, "flow_m3h": 118.0, "load_pct": 60, "ambient_temp_c": 28}


def test_history_grows_with_ticks(client, helpers):
    helpers.step(client, 10)
    h = client.get("/api/telemetry?limit=5").json()
    assert len(h) == 5 and h[-1]["tick"] > h[0]["tick"]


@pytest.mark.parametrize("limit", [0, 601, -1])
def test_history_limit_validated(client, limit):
    assert client.get(f"/api/telemetry?limit={limit}").status_code == 422


def test_ingest_scores_an_external_reading(client):
    r = client.post("/api/telemetry", json=READING)
    assert r.status_code == 200
    s = r.json()
    assert s["scenario"] == "external_feed" and s["status"] == "normal"
    assert s["telemetry"]["vibration_mm_s"] == 2.4


def test_ingest_rejects_physically_impossible_values(client):
    r = client.post("/api/telemetry", json={**READING, "vibration_mm_s": 999})
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "validation_error" and "vibration_mm_s" in body["error"]


def test_ingest_requires_load(client):
    bad = {k: v for k, v in READING.items() if k != "load_pct"}
    assert client.post("/api/telemetry", json=bad).status_code == 422


def test_ingest_detects_an_obvious_fault(client):
    last = None
    for i in range(40):
        wobble = 0.05 * ((i % 5) - 2)  # real sensors are never perfectly flat
        last = client.post("/api/telemetry", json={**READING, "vibration_mm_s": 7.0 + wobble, "bearing_temp_c": 72.0 + wobble,
                                                    "motor_current_a": 41.0 + wobble, "flow_m3h": 118.0 + wobble,
                                                    "discharge_pressure_bar": 5.2 + wobble / 5, "suction_pressure_bar": 1.7 + wobble / 5}).json()
    assert last["status"] != "normal" and last["diagnosis"]["failure_mode"] == "bearing_wear"


def test_flat_lined_feed_is_flagged_as_a_sensor_fault_not_a_pump_fault(client):
    for _ in range(12):
        s = client.post("/api/telemetry", json=READING).json()
    assert s["quality"]["vibration_mm_s"] == "stuck" and s["diagnosis"]["sensor_fault"] is True
