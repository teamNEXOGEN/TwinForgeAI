"""End-to-end story: the demo a judge will watch."""


def test_full_bearing_wear_story(client, helpers):
    assert client.get("/api/state").json()["status"] == "normal"
    client.post("/api/scenarios/inject", json={"scenario": "bearing_wear"})
    seen = []
    for _ in range(95):
        helpers.step(client, 1)
        s = client.get("/api/state").json()["status"]
        if not seen or seen[-1] != s:
            seen.append(s)
    assert seen == ["normal", "warning", "critical"]          # clean escalation, no flapping
    rec = client.get("/api/recommendation").json()
    assert rec["urgency"] == "critical" and "bearings" in rec["action"]
    assert client.post("/api/approval", json={"decision": "approve"}).status_code == 200
    wo = client.post("/api/maintenance/from-recommendation").json()
    assert wo["priority"] == "urgent"
    msgs = [e["message"] for e in client.get("/api/events?limit=50").json()]
    assert any("approved" in m for m in msgs) and any("Scenario injected: bearing_wear" in m for m in msgs)


def test_every_fault_is_caught_before_it_is_too_late(client, helpers):
    for scn in ("bearing_wear", "cavitation", "overheating", "seal_leakage"):
        client.post("/api/replay/reset", json={})
        client.post("/api/scenarios/inject", json={"scenario": scn})
        first_warn = None
        for i in range(90):
            helpers.step(client, 1)
            if first_warn is None and client.get("/api/state").json()["status"] != "normal":
                first_warn = i
        assert first_warn is not None and first_warn < 70, scn


def test_no_false_alarm_on_high_load(client, helpers):
    helpers.inject(client, "high_load_normal")
    for _ in range(120):
        helpers.step(client, 1)
        assert client.get("/api/state").json()["status"] == "normal"


def test_evaluation_metrics_are_honest_and_sane(client, helpers):
    for scn in ("bearing_wear", "cavitation"):
        client.post("/api/scenarios/inject", json={"scenario": scn}); helpers.step(client, 90)
    m = client.get("/api/metrics").json()
    assert m["false_alarm_rate"] == 0 and m["samples"] >= 150
    assert m["recall"] is None or 0 <= m["recall"] <= 1
