def test_forecast_shape(client, helpers):
    helpers.step(client, 20)
    f = client.get("/api/forecast?limit=10").json()
    assert len(f["series"]) == 10
    p = f["series"][-1]
    assert p["rul_p50"] is None and p["rul_p10"] is None and p["rul_p90"] is None
    assert f["rul_hours"] == {"p10": None, "p50": None, "p90": None}
    assert f["rul_reason"] in ("healthy", "no_trend")


def test_risk_rises_and_rul_falls_during_a_fault(client, helpers):
    helpers.inject(client, "bearing_wear", 30)
    early = client.get("/api/forecast").json()
    helpers.step(client, 50)
    late = client.get("/api/forecast").json()
    assert late["risk"] > early["risk"]
    assert late["rul_hours"]["p10"] <= late["rul_hours"]["p50"] <= late["rul_hours"]["p90"]
    if early["rul_hours"]["p50"] is not None:
        assert late["rul_hours"]["p50"] < early["rul_hours"]["p50"]


def test_forecast_limit_validated(client):
    assert client.get("/api/forecast?limit=0").status_code == 422
