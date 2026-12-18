"""Target from the problem statement: real-time response. Budget is generous for slow CI machines."""
import time


def test_state_endpoint_p95_under_50ms(client):
    t = []
    for _ in range(60):
        t0 = time.perf_counter(); client.get("/api/state"); t.append((time.perf_counter() - t0) * 1000)
    assert sorted(t)[int(len(t) * 0.95)] < 50


def test_one_engine_cycle_under_20ms(client, helpers):
    helpers.inject(client, "bearing_wear", 30)
    stats = client.get("/api/metrics").json()
    assert stats["cycle_p95_ms"] is not None and stats["cycle_p95_ms"] < 20


def test_metrics_endpoint_reports_api_latency(client, helpers):
    helpers.step(client, 5)
    for _ in range(5):
        client.get("/api/state")
    assert client.get("/api/metrics").json()["api_p95_ms"] is not None
