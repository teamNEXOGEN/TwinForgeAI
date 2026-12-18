"""A client that drops and comes back must immediately get the *current* state (no stale replay)."""


def test_reconnect_gets_fresh_state_not_old_frames(client, helpers):
    with client.websocket_connect("/ws/state") as ws:
        ws.receive_json()
    helpers.step(client, 5)  # happens while nobody is connected
    with client.websocket_connect("/ws/state") as ws:
        assert ws.receive_json()["data"]["tick"] == client.get("/api/state").json()["tick"]


def test_dead_client_does_not_break_broadcast(client, helpers):
    with client.websocket_connect("/ws/state") as ws:
        ws.receive_json()
    helpers.step(client, 1)  # broadcast to a closed socket must not raise
    assert client.get("/api/health").json()["status"] == "ok"
