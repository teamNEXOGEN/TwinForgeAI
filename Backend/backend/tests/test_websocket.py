def test_first_frame_is_the_current_state(client):
    with client.websocket_connect("/ws/state") as ws:
        first = ws.receive_json()
        assert first["type"] == "state" and first["data"]["status"] == "normal" and "telemetry" in first["data"]


def test_step_is_pushed_to_connected_clients(client, helpers):
    with client.websocket_connect("/ws/state") as ws:
        t0 = ws.receive_json()["data"]["tick"]
        helpers.step(client, 1)
        assert ws.receive_json()["data"]["tick"] == t0 + 1


def test_inject_is_pushed(client, helpers):
    with client.websocket_connect("/ws/state") as ws:
        ws.receive_json()
        client.post("/api/scenarios/inject", json={"scenario": "cavitation"})
        assert ws.receive_json()["data"]["scenario"] == "cavitation"


def test_ping_pong(client):
    with client.websocket_connect("/ws/state") as ws:
        ws.receive_json()
        ws.send_text("ping")
        assert ws.receive_json() == {"type": "pong"}


def test_many_clients_all_get_the_frame(client, helpers):
    conns = [client.websocket_connect("/ws/state") for _ in range(3)]
    sockets = [c.__enter__() for c in conns]
    try:
        for s in sockets:
            s.receive_json()
        helpers.step(client, 1)
        ticks = {s.receive_json()["data"]["tick"] for s in sockets}
        assert len(ticks) == 1
    finally:
        for c in conns:
            c.__exit__(None, None, None)
