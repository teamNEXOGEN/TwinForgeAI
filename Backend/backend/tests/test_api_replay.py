import pytest


def test_pause_play_roundtrip(client):
    assert client.post("/api/replay/play", json={}).json()["playing"] is True
    assert client.get("/api/state").json()["playing"] is True
    assert client.post("/api/replay/pause", json={}).json()["playing"] is False


def test_speed_set_and_validated(client):
    assert client.post("/api/replay/speed", json={"speed": 5}).json()["speed"] == 5
    for bad in ({"speed": 0.01}, {"speed": 99}, {}):
        r = client.post("/api/replay/speed", json=bad)
        assert r.status_code == 422, bad


def test_step_advances_ticks_even_when_paused(client):
    t0 = client.get("/api/state").json()["tick"]
    assert client.post("/api/replay/step", json={"speed": 7}).json()["tick"] == t0 + 7


def test_reset_returns_to_normal_and_restarts_ticks(client, helpers):
    helpers.inject(client, "bearing_wear", 80)
    client.post("/api/replay/reset", json={})
    s = client.get("/api/state").json()
    assert s["scenario"] == "normal_operation" and s["status"] == "normal" and s["tick"] == 1


def test_unknown_action_rejected(client):
    assert client.post("/api/replay/explode", json={}).status_code == 422


def test_status_endpoint(client):
    assert client.get("/api/replay/status").json() == {"ok": True, "playing": False, "speed": 1.0}
