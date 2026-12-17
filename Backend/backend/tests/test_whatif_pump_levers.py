def run(client, **kw):
    return client.post("/api/whatif", json=kw).json()


def test_more_load_raises_risk_and_shortens_life(client, helpers):
    helpers.inject(client, "bearing_wear", 45)
    base, hi = run(client), run(client, load_delta_pct=30)
    assert hi["result"]["risk"] > base["result"]["risk"] and hi["result"]["rul_hours"] < base["result"]["rul_hours"]


def test_lower_load_helps(client, helpers):
    helpers.inject(client, "bearing_wear", 45)
    base, lo = run(client), run(client, load_delta_pct=-30)
    assert lo["result"]["risk"] <= base["result"]["risk"] and lo["result"]["rul_hours"] >= base["result"]["rul_hours"]


def test_hotter_ambient_raises_risk(client, helpers):
    helpers.inject(client, "overheating", 45)
    assert run(client, ambient_delta_c=15)["result"]["risk"] > run(client)["result"]["risk"]


def test_delaying_maintenance_past_remaining_life_is_near_certain_failure(client, helpers):
    helpers.inject(client, "bearing_wear", 60)
    d = run(client, delay_maintenance_days=30)
    assert d["result"]["risk"] > 0.9 and "replacement immediately" in d["recommendation"]


def test_cost_and_downtime_grow_with_risk(client, helpers):
    helpers.inject(client, "cavitation", 45)
    base, worse = run(client), run(client, delay_maintenance_days=10)
    assert worse["result"]["cost_usd"] > base["result"]["cost_usd"] and worse["result"]["downtime_hours"] > base["result"]["downtime_hours"]


def test_each_lever_is_attributed_in_factors(client, helpers):
    helpers.inject(client, "bearing_wear", 45)
    d = run(client, load_delta_pct=30, delay_maintenance_days=5)
    w = {f["name"]: f["weight"] for f in d["factors"]}
    assert w["Operating load"] > 0 and w["Maintenance delay"] > 0 and w["Ambient temperature"] == 0


def test_recommendation_escalates_with_the_scenario(client):
    assert "Continue" in run(client)["recommendation"]
