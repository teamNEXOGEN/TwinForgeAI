"""SQLite access: one shared connection guarded by a lock (the API is light; this is simple and safe)."""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterable

_SCHEMA = Path(__file__).with_name("schema.sql")


class Database:
    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        if self.path != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self.init_schema()

    def init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(_SCHEMA.read_text(encoding="utf-8"))
            existing = {
                r["name"] for r in self._conn.execute("PRAGMA table_info(approvals)").fetchall()
            }
            migrations = [
                ("user", "TEXT NOT NULL DEFAULT 'shift_engineer'"),
                ("reason", "TEXT NOT NULL DEFAULT ''"),
                ("before_action", "TEXT NOT NULL DEFAULT ''"),
                ("after_action", "TEXT NOT NULL DEFAULT ''"),
                ("before_health", "REAL"),
                ("after_health", "REAL"),
                ("component", "TEXT"),
                ("work_order_id", "INTEGER"),
                ("scheduled_for_h", "REAL"),
            ]
            for col, col_def in migrations:
                if col not in existing:
                    self._conn.execute(f"ALTER TABLE approvals ADD COLUMN {col} {col_def}")
            self._conn.commit()

    def execute(self, sql: str, params: Iterable[Any] = ()) -> int:
        """Run a write; returns lastrowid."""
        with self._lock:
            cur = self._conn.execute(sql, tuple(params))
            self._conn.commit()
            return cur.lastrowid

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, tuple(params)).fetchall()

    def query_one(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Row | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def ping(self) -> bool:
        try:
            return self.query_one("SELECT 1 AS ok")["ok"] == 1
        except sqlite3.Error:
            return False

    def close(self) -> None:
        with self._lock:
            self._conn.close()
