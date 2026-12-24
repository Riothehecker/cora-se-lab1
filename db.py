"""SQLite storage for CORA.

The database keeps one row per upload batch and one row per review. Analysis
fields stay NULL until the batch has been analysed successfully.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "cora.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS batches (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at    TEXT NOT NULL,
    source_type   TEXT NOT NULL CHECK (source_type IN ('csv', 'paste')),
    status        TEXT NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending', 'analyzed', 'failed')),
    model         TEXT,
    analyzed_at   TEXT,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS reviews (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id    INTEGER NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    position    INTEGER NOT NULL,
    review_text TEXT NOT NULL,
    sentiment   TEXT CHECK (sentiment IN ('positive', 'neutral', 'negative')),
    score       INTEGER CHECK (score BETWEEN 1 AND 5),
    themes_json TEXT,
    urgency     TEXT CHECK (urgency IN ('low', 'medium', 'high')),
    analyzed_at TEXT,
    UNIQUE (batch_id, position)
);

CREATE INDEX IF NOT EXISTS idx_reviews_batch ON reviews(batch_id);
"""


def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Open a connection with row access by name and foreign keys enabled."""
    path = Path(db_path) if db_path else DEFAULT_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: str | Path | None = None) -> None:
    """Create the database file and tables if they do not exist yet."""
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()
