"""SQLite storage for TwinForgeAI digital-twin snapshots."""

import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone


class SnapshotStore:
    """Store and retrieve digital-twin snapshots using SQLite."""

    def __init__(self, db_path="data/twinforge.db"):
        self.db_path = Path(db_path)

        # Create the parent directory if it does not exist.
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self._initialize_database()

    def _connect(self):
        """Create a database connection."""
        return sqlite3.connect(self.db_path)

    def _initialize_database(self):
        """Create the snapshots table if it does not exist."""

        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    asset_id TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    snapshot_json TEXT NOT NULL
                )
                """
            )

    def save(self, asset_id, snapshot):
        """
        Save a digital-twin snapshot.

        Args:
            asset_id (str): Unique pump identifier.
            snapshot (dict): Snapshot information.

        Returns:
            int: ID of the saved snapshot.
        """

        timestamp = datetime.now(timezone.utc).isoformat()

        snapshot_json = json.dumps(snapshot, default=str)

        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO snapshots (
                    asset_id,
                    timestamp,
                    snapshot_json
                )
                VALUES (?, ?, ?)
                """,
                (asset_id, timestamp, snapshot_json),
            )

            return cursor.lastrowid

    def get_latest(self, asset_id):
        """
        Retrieve the latest snapshot for an asset.

        Returns:
            dict or None: Latest snapshot record.
        """

        with self._connect() as connection:
            connection.row_factory = sqlite3.Row

            row = connection.execute(
                """
                SELECT *
                FROM snapshots
                WHERE asset_id = ?
                ORDER BY timestamp DESC, id DESC
                LIMIT 1
                """,
                (asset_id,),
            ).fetchone()

        if row is None:
            return None

        return {
            "id": row["id"],
            "asset_id": row["asset_id"],
            "timestamp": row["timestamp"],
            "snapshot": json.loads(row["snapshot_json"]),
        }

    def get_history(self, asset_id, limit=100):
        """
        Retrieve recent snapshots for an asset.

        Args:
            asset_id (str): Unique pump identifier.
            limit (int): Maximum number of records.

        Returns:
            list: Snapshot records, newest first.
        """

        if limit <= 0:
            raise ValueError("limit must be greater than zero")

        with self._connect() as connection:
            connection.row_factory = sqlite3.Row

            rows = connection.execute(
                """
                SELECT *
                FROM snapshots
                WHERE asset_id = ?
                ORDER BY timestamp DESC, id DESC
                LIMIT ?
                """,
                (asset_id, limit),
            ).fetchall()

        return [
            {
                "id": row["id"],
                "asset_id": row["asset_id"],
                "timestamp": row["timestamp"],
                "snapshot": json.loads(row["snapshot_json"]),
            }
            for row in rows
        ]

    def delete_asset_history(self, asset_id):
        """Delete all stored snapshots for an asset."""

        with self._connect() as connection:
            cursor = connection.execute(
                """
                DELETE FROM snapshots
                WHERE asset_id = ?
                """,
                (asset_id,),
            )

            return cursor.rowcount


SCHEMA = """
CREATE TABLE IF NOT EXISTS state_history(ts TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, ts TEXT, kind TEXT, body TEXT NOT NULL);
"""


class Store:
    """Persist twin state snapshots and events in SQLite (Blueprint Section 10.12)."""

    def __init__(self, path: str | Path = ":memory:"):
        target = str(path)
        if target != ":memory:":
            Path(target).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(target, check_same_thread=False)
        self.db.executescript(SCHEMA)

    def save_state(self, snap: dict) -> None:
        """Save or replace a snapshot keyed by its data timestamp."""
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO state_history VALUES (?, ?)",
                (snap["timestamp"], json.dumps(snap, default=str)),
            )

    def log(self, ts: str, kind: str, body: dict) -> None:
        """Append an event record (alert, scenario, or maintenance)."""
        with self.db:
            self.db.execute(
                "INSERT INTO events(ts, kind, body) VALUES (?, ?, ?)",
                (ts, kind, json.dumps(body, default=str)),
            )

    def events(self, limit: int = 50) -> list[dict]:
        """Return newest events first."""
        rows = self.db.execute(
            "SELECT ts, kind, body FROM events ORDER BY id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [{"ts": t, "kind": k, **json.loads(b)} for t, k, b in rows]

    def history(self, limit: int = 500) -> list[dict]:
        """Return recent state snapshots ordered oldest-to-newest."""
        rows = self.db.execute(
            "SELECT body FROM state_history ORDER BY ts DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [json.loads(r[0]) for r in reversed(rows)]


SCHEMA = """
CREATE TABLE IF NOT EXISTS state_history(ts TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, ts TEXT, kind TEXT, body TEXT NOT NULL);
"""


class Store:
    """Persist twin state snapshots and events in SQLite (Blueprint Section 10.12)."""

    def __init__(self, path: str | Path = ":memory:"):
        target = str(path)
        if target != ":memory:":
            Path(target).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(target, check_same_thread=False)
        self.db.executescript(SCHEMA)

    def save_state(self, snap: dict) -> None:
        """Save or replace a snapshot keyed by its data timestamp."""
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO state_history VALUES (?, ?)",
                (snap["timestamp"], json.dumps(snap, default=str)),
            )

    def log(self, ts: str, kind: str, body: dict) -> None:
        """Append an event record (alert, scenario, or maintenance)."""
        with self.db:
            self.db.execute(
                "INSERT INTO events(ts, kind, body) VALUES (?, ?, ?)",
                (ts, kind, json.dumps(body, default=str)),
            )

    def events(self, limit: int = 50) -> list[dict]:
        """Return newest events first."""
        rows = self.db.execute(
            "SELECT ts, kind, body FROM events ORDER BY id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [{"ts": t, "kind": k, **json.loads(b)} for t, k, b in rows]

    def history(self, limit: int = 500) -> list[dict]:
        """Return recent state snapshots ordered oldest-to-newest."""
        rows = self.db.execute(
            "SELECT body FROM state_history ORDER BY ts DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [json.loads(r[0]) for r in reversed(rows)]
