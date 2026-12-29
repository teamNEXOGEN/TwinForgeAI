"""Shared fixtures. Every test gets a fresh app, an in-memory database and a paused loop,
so ticks only advance when the test says so (deterministic, no timing flakiness)."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make `app` importable

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture
def settings():
    return Settings(db_path=":memory:", autostart=False, seed=42, log_level="WARNING")


@pytest.fixture
def client(settings):
    headers = {"Authorization": f"Bearer {settings.operator_token}"}
    with TestClient(create_app(settings), headers=headers) as c:
        yield c


def step(client, n=1):
    r = client.post("/api/replay/step", json={"speed": n})
    assert r.status_code == 200, r.text
    return r.json()


def inject(client, scenario, ticks=0):
    r = client.post("/api/scenarios/inject", json={"scenario": scenario})
    assert r.status_code == 200, r.text
    if ticks:
        step(client, ticks)
    return client.get("/api/state").json()


@pytest.fixture
def helpers():
    class H:
        step = staticmethod(step)
        inject = staticmethod(inject)
    return H
