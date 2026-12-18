def test_inject_is_logged_newest_first(client, helpers):
    helpers.inject(client, "bearing_wear")
    helpers.inject(client, "cavitation")
    ev = client.get("/api/events").json()
    msgs = [e["message"] for e in ev]
    assert msgs.index("Scenario injected: cavitation") < msgs.index("Scenario injected: bearing_wear")


def test_status_transitions_are_logged_once_each(client, helpers):
    helpers.inject(client, "bearing_wear", 90)
    changes = [e["message"] for e in client.get("/api/events?limit=50").json() if e["message"].startswith("Status changed")]
    assert len(changes) == 2  # normal->warning, warning->critical: no flapping
    assert "critical" in changes[0]


def test_event_timestamps_are_unique(client, helpers):
    for s in ("bearing_wear", "cavitation", "overheating"):
        helpers.inject(client, s)
    ts = [e["ts"] for e in client.get("/api/events?limit=100").json()]
    assert len(ts) == len(set(ts))


def test_limit_validated(client):
    assert client.get("/api/events?limit=0").status_code == 422
    assert client.get("/api/events?limit=501").status_code == 422
