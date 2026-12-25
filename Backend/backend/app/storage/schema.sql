-- TwinForgeAI backend storage (SQLite). Created idempotently at startup.

CREATE TABLE IF NOT EXISTS twin_states (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    tick      INTEGER NOT NULL,
    ts        INTEGER NOT NULL,
    scenario  TEXT    NOT NULL,
    status    TEXT    NOT NULL,
    risk      REAL    NOT NULL,
    payload   TEXT    NOT NULL            -- full TwinState as JSON
);
CREATE INDEX IF NOT EXISTS idx_twin_states_tick ON twin_states (tick);

CREATE TABLE IF NOT EXISTS events (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    ts       INTEGER NOT NULL,
    level    TEXT    NOT NULL CHECK (level IN ('info','warning','critical')),
    message  TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events (ts);

CREATE TABLE IF NOT EXISTS approvals (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ts              INTEGER NOT NULL,
    decision        TEXT    NOT NULL CHECK (decision IN ('approve','reject','modify')),
    note            TEXT    NOT NULL DEFAULT '',
    user            TEXT    NOT NULL DEFAULT 'shift_engineer',
    reason          TEXT    NOT NULL DEFAULT '',
    before_action   TEXT    NOT NULL DEFAULT '',
    after_action    TEXT    NOT NULL DEFAULT '',
    before_health   REAL,
    after_health    REAL,
    component       TEXT,
    work_order_id   INTEGER,
    scheduled_for_h REAL,
    episode         INTEGER NOT NULL DEFAULT 0   -- one episode = one injected scenario / reset
);
CREATE INDEX IF NOT EXISTS idx_approvals_episode ON approvals (episode);

CREATE TABLE IF NOT EXISTS repair_executions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    ts            INTEGER NOT NULL,
    work_order_id INTEGER,
    episode       INTEGER NOT NULL DEFAULT 0,
    component     TEXT,
    before_health REAL,
    after_health  REAL,
    twin_hour     REAL,
    tick          INTEGER
);

CREATE TABLE IF NOT EXISTS work_orders (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    created_ts    INTEGER NOT NULL,
    component     TEXT,
    action        TEXT    NOT NULL,
    priority      TEXT    NOT NULL DEFAULT 'normal',
    status        TEXT    NOT NULL DEFAULT 'open'
                  CHECK (status IN ('open','scheduled','in_progress','done','cancelled')),
    due_in_hours  REAL,
    note          TEXT    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS whatif_runs (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      INTEGER NOT NULL,
    inputs  TEXT    NOT NULL,
    result  TEXT    NOT NULL
);
