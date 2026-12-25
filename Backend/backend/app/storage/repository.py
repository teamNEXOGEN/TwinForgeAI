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

    # ---- twin states (queued to background WAL writer) ----------------
    def add_state(self, state: dict[str, Any]) -> None:
        self.db.enqueue(
            "INSERT INTO twin_states (tick, ts, scenario, status, risk, payload) VALUES (?,?,?,?,?,?)",
            (state["tick"], state["ts"], state["scenario"], state["status"], state["risk"], json.dumps(state)),
        )
        self._since_prune += 1
        if self._since_prune >= 500:
            self._since_prune = 0
            self.db.enqueue(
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

    # ---- approvals (append-only audit trail) --------------------------
    def _approval(self, r) -> ApprovalRow:
        keys = r.keys()
        wid = r["work_order_id"] if "work_order_id" in keys else None
        after_h = r["after_health"] if "after_health" in keys else None
        if wid is not None and after_h is None:
            ex = self.db.query_one(
                "SELECT after_health FROM repair_executions WHERE work_order_id=? ORDER BY id DESC LIMIT 1",
                (wid,),
            )
            if ex is not None:
                after_h = ex["after_health"]
        return ApprovalRow(
            ts=r["ts"],
            decision=r["decision"],
            note=r["note"],
            episode=r["episode"],
            id=r["id"] if "id" in keys else 0,
            user=r["user"] if "user" in keys else "shift_engineer",
            reason=r["reason"] if "reason" in keys else r["note"],
            before_action=r["before_action"] if "before_action" in keys else "",
            after_action=r["after_action"] if "after_action" in keys else "",
            before_health=r["before_health"] if "before_health" in keys else None,
            after_health=after_h,
            component=r["component"] if "component" in keys else None,
            work_order_id=wid,
            scheduled_for_h=r["scheduled_for_h"] if "scheduled_for_h" in keys else None,
        )

    def add_approval(
        self,
        decision: str,
        note: str,
        episode: int,
        *,
        user: str = "shift_engineer",
        reason: str = "",
        before_action: str = "",
        after_action: str = "",
        before_health: Optional[float] = None,
        after_health: Optional[float] = None,
        component: Optional[str] = None,
        work_order_id: Optional[int] = None,
        scheduled_for_h: Optional[float] = None,
    ) -> ApprovalRow:
        ts = _now_ms()
        clean_reason = reason or note
        aid = self.db.execute(
            """INSERT INTO approvals
            (ts, decision, note, user, reason, before_action, after_action, before_health, after_health, component, work_order_id, scheduled_for_h, episode)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                ts,
                decision,
                clean_reason,
                user or "shift_engineer",
                clean_reason,
                before_action,
                after_action,
                before_health,
                after_health,
                component,
                work_order_id,
                scheduled_for_h,
                episode,
            ),
        )
        return ApprovalRow(
            ts=ts,
            decision=decision,
            note=clean_reason,
            episode=episode,
            id=aid,
            user=user or "shift_engineer",
            reason=clean_reason,
            before_action=before_action,
            after_action=after_action,
            before_health=before_health,
            after_health=after_health,
            component=component,
            work_order_id=work_order_id,
            scheduled_for_h=scheduled_for_h,
        )

    def latest_approval(self, episode: int) -> Optional[ApprovalRow]:
        r = self.db.query_one(
            "SELECT * FROM approvals WHERE episode=? ORDER BY id DESC LIMIT 1", (episode,)
        )
        return self._approval(r) if r else None

    def list_approvals(self, limit: int = 500) -> list[ApprovalRow]:
        rows = self.db.query("SELECT * FROM approvals ORDER BY id ASC LIMIT ?", (limit,))
        return [self._approval(r) for r in rows]

    def record_repair_execution(
        self,
        *,
        work_order_id: Optional[int],
        episode: int,
        component: Optional[str],
        before_health: Optional[float],
        after_health: Optional[float],
        twin_hour: Optional[float],
        tick: int,
    ) -> None:
        self.db.execute(
            """INSERT INTO repair_executions
            (ts, work_order_id, episode, component, before_health, after_health, twin_hour, tick)
            VALUES (?,?,?,?,?,?,?,?)""",
            (_now_ms(), work_order_id, episode, component, before_health, after_health, twin_hour, tick),
        )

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
        self.db.enqueue("INSERT INTO whatif_runs (ts, inputs, result) VALUES (?,?,?)", (_now_ms(), json.dumps(inputs), json.dumps(result)))
