def test_normal_operation_recommendation(client):
    r = client.get("/api/recommendation").json()
    assert r["urgency"] == "normal" and "Continue" in r["action"] and r["cost_if_ignored_usd"] == 0


def test_critical_fault_says_stop_and_service(client, helpers):
    helpers.inject(client, "bearing_wear", 85)
    r = client.get("/api/recommendation").json()
    assert r["urgency"] == "critical" and "bearings" in r["action"] and r["cost_if_ignored_usd"] > 0
    assert any("RUL" in line for line in r["explanation"])


def test_warning_schedules_maintenance(client, helpers):
    s = helpers.inject(client, "overheating", 58)
    r = client.get("/api/recommendation").json()
    assert s["status"] == "warning" and "Schedule motor maintenance" in r["action"]


def test_sensor_fault_recommends_instrument_check_not_pump_repair(client, helpers):
    helpers.inject(client, "sensor_stuck", 15)
    r = client.get("/api/recommendation").json()
    assert "sensor" in r["action"].lower() and "healthy" in r["action"] and r["component"] is None


def test_approval_attaches_and_resets_with_a_new_episode(client, helpers):
    helpers.inject(client, "cavitation", 60)
    assert client.get("/api/recommendation").json()["approval"] is None
    client.post("/api/approval", json={"decision": "approve"})
    assert client.get("/api/recommendation").json()["approval"]["decision"] == "approve"
    helpers.inject(client, "seal_leakage", 5)  # new episode
    assert client.get("/api/recommendation").json()["approval"] is None
