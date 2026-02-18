"""SQLite database initialization and connection management."""

import sqlite3
from contextlib import contextmanager
from crm.config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    email            TEXT    UNIQUE NOT NULL,
    name             TEXT,
    company          TEXT,
    role             TEXT,
    how_known        TEXT,       -- 'email', 'meeting', 'both'
    first_seen       TEXT,
    last_interaction TEXT,
    interaction_count INTEGER DEFAULT 0,
    email_count      INTEGER DEFAULT 0,
    meeting_count    INTEGER DEFAULT 0,
    health_score     REAL    DEFAULT 100.0,
    notes            TEXT,
    is_noise         INTEGER DEFAULT 0,
    merged_into      INTEGER REFERENCES contacts(id),
    created_at       TEXT    DEFAULT (datetime('now')),
    updated_at       TEXT    DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS interactions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    type        TEXT    NOT NULL,   -- 'email_sent', 'email_received', 'meeting'
    subject     TEXT,
    date        TEXT    NOT NULL,
    summary     TEXT,
    thread_id   TEXT,
    event_id    TEXT,
    direction   TEXT,
    created_at  TEXT    DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS reminders (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id    INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    title         TEXT    NOT NULL,
    due_date      TEXT,
    status        TEXT    DEFAULT 'pending',  -- 'pending', 'snoozed', 'done'
    snoozed_until TEXT,
    created_at    TEXT    DEFAULT (datetime('now')),
    updated_at    TEXT    DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS contact_embeddings (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id     INTEGER UNIQUE NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    embedding_text TEXT,
    embedding      BLOB    NOT NULL,
    updated_at     TEXT    DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS box_documents (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id      INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    box_file_id     TEXT    NOT NULL,
    name            TEXT,
    url             TEXT,
    file_type       TEXT,
    relevance_score REAL    DEFAULT 0.8,
    created_at      TEXT    DEFAULT (datetime('now')),
    UNIQUE(contact_id, box_file_id)
);

CREATE TABLE IF NOT EXISTS duplicate_suggestions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id_a    INTEGER NOT NULL REFERENCES contacts(id),
    contact_id_b    INTEGER NOT NULL REFERENCES contacts(id),
    similarity_score REAL,
    reason          TEXT,
    status          TEXT    DEFAULT 'pending',  -- 'pending', 'merged', 'dismissed'
    created_at      TEXT    DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sync_state (
    key        TEXT PRIMARY KEY,
    value      TEXT,
    updated_at TEXT DEFAULT (datetime('now'))
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_interactions_contact ON interactions(contact_id);
CREATE INDEX IF NOT EXISTS idx_interactions_date    ON interactions(date);
CREATE INDEX IF NOT EXISTS idx_reminders_contact    ON reminders(contact_id);
CREATE INDEX IF NOT EXISTS idx_reminders_status     ON reminders(status);
CREATE INDEX IF NOT EXISTS idx_contacts_company     ON contacts(company);
CREATE INDEX IF NOT EXISTS idx_contacts_health      ON contacts(health_score);
CREATE INDEX IF NOT EXISTS idx_contacts_noise       ON contacts(is_noise);
CREATE INDEX IF NOT EXISTS idx_contacts_last        ON contacts(last_interaction);
"""


def _ensure_dir():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def get_connection() -> sqlite3.Connection:
    _ensure_dir()
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


@contextmanager
def db():
    """Context manager that yields a connection and auto-commits or rolls back."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Create all tables and indexes if they don't exist."""
    with db() as conn:
        conn.executescript(SCHEMA)


def get_sync_state(key: str, default=None):
    with db() as conn:
        row = conn.execute("SELECT value FROM sync_state WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_sync_state(key: str, value: str):
    with db() as conn:
        conn.execute(
            "INSERT INTO sync_state (key, value, updated_at) VALUES (?, ?, datetime('now')) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (key, value),
        )
