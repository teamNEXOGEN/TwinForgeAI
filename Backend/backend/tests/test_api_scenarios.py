import pytest

from app.services.scenario_catalog import list_scenario_names

ALL = set(list_scenario_names(include_extended=True))


def test_lists_all_scenarios(client):
    assert set(client.get("/api/scenarios").json()) == ALL
    assert len(ALL) == 18


def test_lists_scenario_metadata(client):
    meta = client.get("/api/scenarios/metadata").json()
    assert len(meta) == 18
    by_name = {m["name"]: m for m in meta}
    assert by_name["bearing_wear"]["expected_component"] == "bearing"
    assert by_name["bearing_wear"]["expected_lead_time_h"] == 24.0
    assert by_name["multi_fault"]["faults"] == ["bearing_wear", "overheating"]


@pytest.mark.parametrize("name", sorted(ALL))
def test_every_scenario_can_be_injected_and_ticked(client, helpers, name):
    s = helpers.inject(client, name, 5)
    assert s["scenario"] == name and 0 <= s["risk"] <= 1


def test_unknown_scenario_is_a_clear_422_with_valid_names(client):
    r = client.post("/api/scenarios/inject", json={"scenario": "meltdown"})
    assert r.status_code == 422 and r.json()["code"] == "validation_error"
    assert "bearing_wear" in r.json()["error"]
    assert set(r.json()["detail"]["valid_scenarios"]) == ALL


def test_invalid_inject_params_return_422(client):
    assert client.post("/api/scenarios/inject", json={}).status_code == 422
    assert client.post("/api/scenarios/inject", json={"scenario": "bearing_wear", "severity": 1.5}).status_code == 422
    assert client.post("/api/scenarios/inject", json={"scenario": "bearing_wear", "severity": -0.1}).status_code == 422
    assert client.post("/api/scenarios/inject", json={"scenario": "bearing_wear", "seed": -1}).status_code == 422
