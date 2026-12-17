import pytest

ALL = {"normal_operation", "high_load_normal", "bearing_wear", "cavitation", "overheating", "seal_leakage", "sensor_stuck", "sensor_dropout", "sensor_drift"}


def test_lists_all_scenarios(client):
    assert set(client.get("/api/scenarios").json()) == ALL


@pytest.mark.parametrize("name", sorted(ALL))
def test_every_scenario_can_be_injected_and_ticked(client, helpers, name):
    s = helpers.inject(client, name, 5)
    assert s["scenario"] == name and 0 <= s["risk"] <= 1


def test_unknown_scenario_is_a_clear_400(client):
    r = client.post("/api/scenarios/inject", json={"scenario": "meltdown"})
    assert r.status_code == 400 and "unknown scenario" in r.json()["error"] and r.json()["code"] == "bad_request"


def test_missing_scenario_is_422(client):
    assert client.post("/api/scenarios/inject", json={}).status_code == 422
