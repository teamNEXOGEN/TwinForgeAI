import pytest


def run(client, **kw):
    r = client.post("/api/whatif", json=kw)
    assert r.status_code == 200, r.text
    return r.json()


def test_whatif_zero_change_equals_baseline(client, helpers):
    """A what-if that changes nothing must reproduce its own baseline exactly (regression: E-005)."""
    for state in ("normal", "faulty"):
        if state == "faulty":
            helpers.inject(client, "bearing_wear", 50)
        d = run(client)
        assert d["result"] == d["baseline"]
        assert all(p["baseline_risk"] == p["scenario_risk"] for p in d["trajectory"])


def test_response_shape(client):
    d = run(client, load_delta_pct=20)
    assert set(d) >= {"inputs", "baseline", "result", "recommendation", "factors", "trajectory", "compute_ms"}
    assert len(d["trajectory"]) == 15 and d["trajectory"][0]["day"] == 0
    assert {f["name"] for f in d["factors"]} == {"Operating load", "Ambient temperature", "Maintenance delay"}


@pytest.mark.parametrize("bad", [{"load_delta_pct": 999}, {"ambient_delta_c": -99}, {"delay_maintenance_days": -1}, {"delay_maintenance_days": 61}])
def test_out_of_range_levers_rejected_with_clear_error(client, bad):
    r = client.post("/api/whatif", json=bad)
    assert r.status_code == 422 and r.json()["code"] == "validation_error"


def test_whatif_is_fast(client):
    assert run(client, load_delta_pct=30)["compute_ms"] < 100


def test_whatif_does_not_change_the_live_twin(client, helpers):
    helpers.inject(client, "bearing_wear", 40)
    before = client.get("/api/state").json()
    run(client, load_delta_pct=50, delay_maintenance_days=30)
    after = client.get("/api/state").json()
    assert (before["risk"], before["tick"], before["status"]) == (after["risk"], after["tick"], after["status"])
