import pytest


@pytest.mark.parametrize("decision", ["approve", "reject", "modify"])
def test_decisions_are_recorded_and_logged(client, helpers, decision):
    helpers.inject(client, "bearing_wear", 60)
    r = client.post("/api/approval", json={"decision": decision, "note": "checked with shift lead"})
    assert r.status_code == 200 and r.json()["decision"] == decision
    assert client.get("/api/approval").json()["decision"] == decision
    expected = {"approve": "approved", "reject": "rejected", "modify": "modified"}[decision]
    assert any(expected in e["message"] for e in client.get("/api/events").json())


def test_invalid_decision_rejected(client):
    r = client.post("/api/approval", json={"decision": "maybe"})
    assert r.status_code == 422 and r.json()["code"] == "validation_error"


def test_note_length_limited(client):
    assert client.post("/api/approval", json={"decision": "approve", "note": "x" * 1001}).status_code == 422


def test_latest_decision_wins(client, helpers):
    helpers.inject(client, "cavitation", 50)
    client.post("/api/approval", json={"decision": "modify"})
    client.post("/api/approval", json={"decision": "approve"})
    assert client.get("/api/approval").json()["decision"] == "approve"


def test_no_decision_yet_is_null(client):
    assert client.get("/api/approval").json() is None
