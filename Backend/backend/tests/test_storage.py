import pytest

from app.storage.db import Database
from app.storage.repository import Repository


@pytest.fixture
def repo():
    return Repository(Database(":memory:"))


@pytest.fixture(autouse=True)
def _init(repo):
    repo.db.init_schema()


def test_events_timestamps_strictly_increase_even_in_the_same_millisecond(repo):
    ts = [repo.add_event("info", f"e{i}").ts for i in range(50)]
    assert ts == sorted(set(ts))


def test_events_newest_first_and_limited(repo):
    for i in range(10):
        repo.add_event("info", f"e{i}")
    ev = repo.list_events(3)
    assert [e.message for e in ev] == ["e9", "e8", "e7"]


def test_approval_is_scoped_to_an_episode(repo):
    repo.add_approval("approve", "", episode=1)
    assert repo.latest_approval(1).decision == "approve"
    assert repo.latest_approval(2) is None


def test_work_order_lifecycle(repo):
    wo = repo.add_work_order("bearings", "Replace", "high", 24, "")
    assert repo.update_work_order(wo.id, "done", "ok").status == "done"
    assert repo.update_work_order(999, "done", None) is None
    assert [w.id for w in repo.list_work_orders("open")] == []


def test_state_persistence_roundtrip(repo):
    repo.add_state({"tick": 1, "ts": 1, "scenario": "x", "status": "normal", "risk": 0.1})
    assert repo.count_states() == 1 and repo.recent_states(5)[0]["tick"] == 1
    repo.clear_states()
    assert repo.count_states() == 0


def test_survives_restart_with_a_file_db(tmp_path):
    path = tmp_path / "t.db"
    db = Database(path); db.init_schema()
    Repository(db).add_event("info", "before restart"); db.close()
    db2 = Database(path); db2.init_schema()
    r2 = Repository(db2)
    assert r2.list_events(5)[0].message == "before restart"
    assert r2.add_event("info", "after").ts > r2.list_events(5)[1].ts  # ts keeps increasing across restarts
