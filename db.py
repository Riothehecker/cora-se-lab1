"""SQLite storage for CORA reviews and analysis results.

One row per review. Intake stores only ``review_id``, ``text`` and
``uploaded_at``; the analysis fields stay NULL until ``POST /api/analyze``
saves a complete, validated batch atomically.
"""

from __future__ import annotations

import json
import math
import sqlite3
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "cora.db"

SENTIMENTS = ("positive", "neutral", "negative")
URGENCIES = ("low", "medium", "high")
RESULT_KEYS = ("review_id", "text", "sentiment", "score", "themes", "urgency")
RESULT_KEY_SET = frozenset(RESULT_KEYS)
REQUIRED_COLUMNS = frozenset(
    {
        "id",
        "review_id",
        "text",
        "sentiment",
        "score",
        "themes_json",
        "urgency",
        "uploaded_at",
        "analyzed_at",
    }
)
LEGACY_COLUMNS = frozenset({"batch_id", "review_text", "position"})
SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS reviews (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    review_id     TEXT NOT NULL UNIQUE CHECK (length(trim(review_id)) > 0),
    text          TEXT NOT NULL CHECK (length(trim(text)) > 0),
    sentiment     TEXT CHECK (sentiment IS NULL OR sentiment IN ('positive', 'neutral', 'negative')),
    score         REAL CHECK (
                      score IS NULL OR (
                          typeof(score) IN ('real', 'integer')
                          AND score >= -1.0 AND score <= 1.0
                      )
                  ),
    themes_json   TEXT CHECK (
                      themes_json IS NULL OR (
                          json_valid(themes_json)
                          AND json_type(themes_json) = 'array'
                          AND json_array_length(themes_json) > 0
                      )
                  ),
    urgency       TEXT CHECK (urgency IS NULL OR urgency IN ('low', 'medium', 'high')),
    uploaded_at   TEXT NOT NULL,
    analyzed_at   TEXT,
    CHECK (
        (analyzed_at IS NULL
            AND sentiment IS NULL AND score IS NULL
            AND themes_json IS NULL AND urgency IS NULL)
        OR
        (analyzed_at IS NOT NULL
            AND sentiment IS NOT NULL AND score IS NOT NULL
            AND themes_json IS NOT NULL AND urgency IS NOT NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_reviews_analyzed_at ON reviews(analyzed_at);
"""


class DuplicateReviewError(Exception):
    """Raised when a review_id is already stored in the database."""


class ResultValidationError(Exception):
    """Raised when analysis output does not match the shared review contract."""


def _utc_now() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


def _short(value: Any, limit: int = 80) -> str:
    text = str(value)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Open a connection with row access by name and foreign keys enabled."""
    path = Path(db_path) if db_path else DEFAULT_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}


def _has_legacy_schema(conn: sqlite3.Connection) -> bool:
    columns = _table_columns(conn, "reviews")
    if not columns:
        return False
    if not REQUIRED_COLUMNS <= columns:
        return True
    return bool(LEGACY_COLUMNS & columns)


def init_db(db_path: str | Path | None = None) -> None:
    """Create the schema, rebuilding an old untracked skeleton database if found."""
    conn = connect(db_path)
    try:
        if _has_legacy_schema(conn):
            conn.execute("DROP TABLE IF EXISTS reviews")
            conn.execute("DROP TABLE IF EXISTS batches")
            conn.commit()
        conn.executescript(SCHEMA)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()
    finally:
        conn.close()


def insert_reviews(
    db_path: str | Path | None,
    reviews: Sequence[Mapping[str, str]],
) -> int:
    """Insert a validated upload atomically and return the number of rows added.

    Raises :class:`DuplicateReviewError` if any review_id already exists; no
    rows are inserted in that case.
    """
    items = [(review["review_id"], review["text"]) for review in reviews]
    if not items:
        return 0
    uploaded_at = _utc_now()
    conn = connect(db_path)
    try:
        with conn:
            for review_id, _ in items:
                exists = conn.execute(
                    "SELECT 1 FROM reviews WHERE review_id = ?", (review_id,)
                ).fetchone()
                if exists is not None:
                    raise DuplicateReviewError(
                        f"Review ID '{_short(review_id)}' already exists."
                    )
            conn.executemany(
                "INSERT INTO reviews (review_id, text, uploaded_at) VALUES (?, ?, ?)",
                [(review_id, text, uploaded_at) for review_id, text in items],
            )
        return len(items)
    except sqlite3.IntegrityError as exc:
        if "reviews.review_id" in str(exc):
            raise DuplicateReviewError(
                "One or more review IDs already exist."
            ) from None
        raise
    finally:
        conn.close()


def get_pending_reviews(
    db_path: str | Path | None = None,
) -> list[dict[str, str]]:
    """Return unprocessed reviews in upload order as {review_id, text}."""
    conn = connect(db_path)
    try:
        rows = conn.execute(
            "SELECT review_id, text FROM reviews "
            "WHERE analyzed_at IS NULL ORDER BY id ASC"
        ).fetchall()
        return [{"review_id": row["review_id"], "text": row["text"]} for row in rows]
    finally:
        conn.close()


def validate_analysis_results(
    results: Any,
    pending: Sequence[Mapping[str, str]],
) -> list[dict[str, Any]]:
    """Validate pipeline output against pending reviews and the shared contract."""
    if results is None or isinstance(results, (str, bytes, bytearray, Mapping)):
        raise ResultValidationError(
            "Analysis pipeline did not return a list of review results."
        )
    try:
        items = list(results)
    except TypeError:
        raise ResultValidationError(
            "Analysis pipeline did not return a list of review results."
        ) from None

    pending_by_id = {str(review["review_id"]): review["text"] for review in pending}
    if len(items) != len(pending_by_id):
        raise ResultValidationError(
            f"Analysis pipeline returned {len(items)} results for "
            f"{len(pending_by_id)} pending reviews."
        )

    validated: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(items, start=1):
        label = f"Analysis result {index}"
        if not isinstance(item, Mapping):
            raise ResultValidationError(f"{label} must be an object.")
        if set(item.keys()) != RESULT_KEY_SET:
            raise ResultValidationError(
                f"{label} must contain exactly these keys: {', '.join(RESULT_KEYS)}."
            )

        review_id = item["review_id"]
        text = item["text"]
        sentiment = item["sentiment"]
        score = item["score"]
        themes = item["themes"]
        urgency = item["urgency"]

        if not isinstance(review_id, str) or review_id not in pending_by_id:
            raise ResultValidationError(
                f"{label} refers to a review that is not pending."
            )
        if review_id in seen:
            raise ResultValidationError(
                f"{label} duplicates review_id '{_short(review_id)}'."
            )
        if not isinstance(text, str) or text != pending_by_id[review_id]:
            raise ResultValidationError(
                f"{label} text does not match pending review '{_short(review_id)}'."
            )
        if not isinstance(sentiment, str) or sentiment not in SENTIMENTS:
            raise ResultValidationError(
                f"{label} has an invalid sentiment for '{_short(review_id)}'."
            )
        if (
            isinstance(score, bool)
            or not isinstance(score, (int, float))
            or not math.isfinite(float(score))
            or not -1.0 <= float(score) <= 1.0
        ):
            raise ResultValidationError(
                f"{label} has an invalid score for '{_short(review_id)}'."
            )
        if (
            not isinstance(themes, list)
            or not themes
            or any(not isinstance(theme, str) or not theme.strip() for theme in themes)
        ):
            raise ResultValidationError(
                f"{label} has invalid themes for '{_short(review_id)}'."
            )
        if not isinstance(urgency, str) or urgency not in URGENCIES:
            raise ResultValidationError(
                f"{label} has an invalid urgency for '{_short(review_id)}'."
            )

        seen.add(review_id)
        validated.append(
            {
                "review_id": review_id,
                "text": text,
                "sentiment": sentiment,
                "score": float(score),
                "themes": list(themes),
                "urgency": urgency,
            }
        )

    if len(seen) != len(pending_by_id):
        missing = sorted(set(pending_by_id) - seen)
        raise ResultValidationError(
            "Analysis pipeline omitted pending reviews: "
            + ", ".join(_short(review_id) for review_id in missing)
            + "."
        )
    return validated


def save_analysis_results(
    db_path: str | Path | None,
    results: Sequence[Mapping[str, Any]],
) -> int:
    """Persist validated analysis rows in one transaction.

    Every row must still be pending; if any update misses, the whole batch is
    rolled back and no review is marked analysed.
    """
    rows = list(results)
    if not rows:
        return 0
    analyzed_at = _utc_now()
    conn = connect(db_path)
    try:
        with conn:
            for item in rows:
                themes_json = json.dumps(list(item["themes"]), ensure_ascii=False)
                cursor = conn.execute(
                    """
                    UPDATE reviews
                       SET sentiment = ?, score = ?, themes_json = ?,
                           urgency = ?, analyzed_at = ?
                     WHERE review_id = ? AND analyzed_at IS NULL
                    """,
                    (
                        item["sentiment"],
                        float(item["score"]),
                        themes_json,
                        item["urgency"],
                        analyzed_at,
                        item["review_id"],
                    ),
                )
                if cursor.rowcount != 1:
                    raise ResultValidationError(
                        f"Review '{_short(item['review_id'])}' is no longer pending; "
                        "no results were saved."
                    )
        return len(rows)
    finally:
        conn.close()


def get_analyzed_results(
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return all analysed reviews in upload order with the exact six keys."""
    conn = connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT review_id, text, sentiment, score, themes_json, urgency
              FROM reviews
             WHERE analyzed_at IS NOT NULL
             ORDER BY id ASC
            """
        ).fetchall()
    finally:
        conn.close()

    results: list[dict[str, Any]] = []
    for row in rows:
        themes = json.loads(row["themes_json"])
        if not isinstance(themes, list):
            raise ValueError("Stored themes_json is not a JSON array.")
        results.append(
            {
                "review_id": row["review_id"],
                "text": row["text"],
                "sentiment": row["sentiment"],
                "score": float(row["score"]),
                "themes": themes,
                "urgency": row["urgency"],
            }
        )
    return results
