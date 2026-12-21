"""Repository: the only place that knows SQL. Services and routes call these methods."""
from __future__ import annotations

import json
import time
from typing import Any, Optional

from .db import Database
from .models import ApprovalRow, EventRow, WorkOrderRow

KEEP_STATES = 5000  # twin_states rows retained (older ones pruned)


def _now_ms() -> int:
    return int(time.time() * 1000)


class Repository:
    def __init__(self, db: Database):
        self.db = db
        self._since_prune = 0
        row = db.query_one("SELECT MAX(ts) AS m FROM events")
        self._last_event_ts = (row["m"] or 0) if row else 0

    # ---- twin states -------------------------------------------------
    def add_state(self, state: dict[str, Any]) -> None:
        self.db.execute(
            "INSERT INTO twin_states (tick, ts, scenario, status, risk, payload) VALUES (?,?,?,?,?,?)",
            (state["tick"], state["ts"], state["scenario"], state["status"], state["risk"], json.dumps(state)),
        )
        self._since_prune += 1
        if self._since_prune >= 500:
            self._since_prune = 0
            self.db.execute(
                "DELETE FROM twin_states WHERE id <= (SELECT MAX(id) FROM twin_states) - ?", (KEEP_STATES,)
            )

    def recent_states(self, limit: int = 120) -> list[dict[str, Any]]:
        rows = self.db.query("SELECT payload FROM twin_states ORDER BY id DESC LIMIT ?", (limit,))
        return [json.loads(r["payload"]) for r in reversed(rows)]

    def count_states(self) -> int:
        return self.db.query_one("SELECT COUNT(*) AS n FROM twin_states")["n"]

    def clear_states(self) -> None:
        self.db.execute("DELETE FROM twin_states")

    # ---- events -------------------------------------------------------
    def add_event(self, level: str, message: str, ts: Optional[int] = None) -> EventRow:
        ts = max(ts or _now_ms(), self._last_event_ts + 1)  # strictly increasing: usable as a unique key
        self._last_event_ts = ts
        self.db.execute("INSERT INTO events (ts, level, message) VALUES (?,?,?)", (ts, level, message))
        return EventRow(ts, level, message)

    def list_events(self, limit: int = 100) -> list[EventRow]:
        rows = self.db.query("SELECT ts, level, message FROM events ORDER BY id DESC LIMIT ?", (limit,))
        return [EventRow(r["ts"], r["level"], r["message"]) for r in rows]

    def count_events(self) -> int:
        return int(self.db.query_one("SELECT COUNT(*) AS n FROM events")["n"])

    # ---- approvals ----------------------------------------------------
    def add_approval(self, decision: str, note: str, episode: int) -> ApprovalRow:
        ts = _now_ms()
        self.db.execute("INSERT INTO approvals (ts, decision, note, episode) VALUES (?,?,?,?)", (ts, decision, note, episode))
        return ApprovalRow(ts, decision, note, episode)

    def latest_approval(self, episode: int) -> Optional[ApprovalRow]:
        r = self.db.query_one(
            "SELECT ts, decision, note, episode FROM approvals WHERE episode=? ORDER BY id DESC LIMIT 1", (episode,)
        )
        return ApprovalRow(r["ts"], r["decision"], r["note"], r["episode"]) if r else None

    # ---- work orders --------------------------------------------------
    @staticmethod
    def _wo(r) -> WorkOrderRow:
        return WorkOrderRow(r["id"], r["created_ts"], r["component"], r["action"], r["priority"], r["status"], r["due_in_hours"], r["note"])

    def add_work_order(self, component, action, priority, due_in_hours, note) -> WorkOrderRow:
        wid = self.db.execute(
            "INSERT INTO work_orders (created_ts, component, action, priority, due_in_hours, note) VALUES (?,?,?,?,?,?)",
            (_now_ms(), component, action, priority, due_in_hours, note),
        )
        return self.get_work_order(wid)  # type: ignore[return-value]

    def get_work_order(self, wid: int) -> Optional[WorkOrderRow]:
        r = self.db.query_one("SELECT * FROM work_orders WHERE id=?", (wid,))
        return self._wo(r) if r else None

    def list_work_orders(self, status: Optional[str] = None) -> list[WorkOrderRow]:
        if status:
            rows = self.db.query("SELECT * FROM work_orders WHERE status=? ORDER BY id DESC", (status,))
        else:
            rows = self.db.query("SELECT * FROM work_orders ORDER BY id DESC")
        return [self._wo(r) for r in rows]

    def update_work_order(self, wid: int, status: Optional[str], note: Optional[str]) -> Optional[WorkOrderRow]:
        cur = self.get_work_order(wid)
        if cur is None:
            return None
        self.db.execute(
            "UPDATE work_orders SET status=?, note=? WHERE id=?",
            (status or cur.status, cur.note if note is None else note, wid),
        )
        return self.get_work_order(wid)

    # ---- what-if log --------------------------------------------------
    def add_whatif_run(self, inputs: dict, result: dict) -> None:
        self.db.execute("INSERT INTO whatif_runs (ts, inputs, result) VALUES (?,?,?)", (_now_ms(), json.dumps(inputs), json.dumps(result)))
