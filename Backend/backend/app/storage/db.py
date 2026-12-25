"""SQLite access with WAL mode and non-blocking batched background commit queue."""
from __future__ import annotations

import queue
import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterable

_SCHEMA = Path(__file__).with_name("schema.sql")


class Database:
    def __init__(
        self,
        path: str | Path,
        *,
        batch_size: int = 32,
        flush_interval_s: float = 0.05,
    ):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        if self.path != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self.init_schema()

        self._batch_size = max(1, int(batch_size))
        self._flush_interval_s = max(0.01, float(flush_interval_s))
        self._write_q: queue.Queue[tuple[str, tuple[Any, ...]] | None] = queue.Queue()
        self._flush_done = threading.Event()
        self._stop_flag = False
        self._committed_ops = 0
        self._committed_batches = 0
        self._writer_thread = threading.Thread(
            target=self._writer_loop,
            name="twinforge-sqlite-wal-writer",
            daemon=True,
        )
        self._writer_thread.start()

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

    def enqueue(self, sql: str, params: Iterable[Any] = ()) -> None:
        """Queue a write non-blockingly for batched WAL transaction commit."""
        if self._stop_flag:
            self.execute(sql, params)
            return
        self._write_q.put((sql, tuple(params)))

    def _drain_batch(self, first: tuple[str, tuple[Any, ...]]) -> bool:
        batch: list[tuple[str, tuple[Any, ...]]] = [first]
        stop_after = False
        while len(batch) < self._batch_size:
            try:
                nxt = self._write_q.get_nowait()
            except queue.Empty:
                break
            if nxt is None:
                stop_after = True
                break
            batch.append(nxt)
        with self._lock:
            try:
                self._conn.execute("BEGIN")
                for sql, params in batch:
                    self._conn.execute(sql, params)
                self._conn.commit()
                self._committed_ops += len(batch)
                self._committed_batches += 1
            except Exception:
                self._conn.rollback()
                raise
        return stop_after

    def _writer_loop(self) -> None:
        while not self._stop_flag or not self._write_q.empty():
            try:
                item = self._write_q.get(timeout=self._flush_interval_s)
            except queue.Empty:
                self._flush_done.set()
                continue
            if item is None:
                self._flush_done.set()
                break
            self._flush_done.clear()
            stop_after = self._drain_batch(item)
            if self._write_q.empty():
                self._flush_done.set()
            if stop_after:
                break

    def flush(self, timeout_s: float = 2.0) -> None:
        """Flush queued writes immediately on the current lock (for read-after-write or shutdown)."""
        drained: list[tuple[str, tuple[Any, ...]]] = []
        while True:
            try:
                item = self._write_q.get_nowait()
            except queue.Empty:
                break
            if item is None:
                continue
            drained.append(item)
        if drained:
            with self._lock:
                self._conn.execute("BEGIN")
                for sql, params in drained:
                    self._conn.execute(sql, params)
                self._conn.commit()
                self._committed_ops += len(drained)
                self._committed_batches += 1
        self._flush_done.set()

    def stats(self) -> dict[str, int]:
        return {
            "queued_writes": self._write_q.qsize(),
            "committed_ops": self._committed_ops,
            "committed_batches": self._committed_batches,
        }

    def execute(self, sql: str, params: Iterable[Any] = ()) -> int:
        """Flush pending batch and run an immediate write; returns lastrowid."""
        self.flush()
        with self._lock:
            cur = self._conn.execute(sql, tuple(params))
            self._conn.commit()
            return cur.lastrowid

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
        self.flush()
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
        self._stop_flag = True
        self.flush()
        self._write_q.put(None)
        if self._writer_thread.is_alive():
            self._writer_thread.join(timeout=2.0)
        with self._lock:
            self._conn.close()
