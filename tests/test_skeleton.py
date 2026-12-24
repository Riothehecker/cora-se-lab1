"""Smoke tests for the Flask shell, health check, schema and sample CSV."""

import csv
import sqlite3
from pathlib import Path

import db

ROOT = Path(__file__).resolve().parents[1]


def test_health_endpoint(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.is_json
    assert response.get_json() == {
        "ok": True,
        "data": {"status": "ok", "service": "CORA"},
    }


def test_index_page_renders(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"CORA" in response.data
    assert b"dashboard.js" in response.data


def test_database_schema_is_created(tmp_path):
    path = tmp_path / "schema.db"
    db.init_db(path)
    conn = db.connect(path)
    try:
        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        columns = {
            row["name"]: row for row in conn.execute("PRAGMA table_info(reviews)")
        }
        index_names = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'index'")
        }
        table_sql = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'reviews'"
        ).fetchone()["sql"]
    finally:
        conn.close()

    assert "reviews" in tables
    assert "batches" not in tables
    assert {
        "id",
        "review_id",
        "text",
        "sentiment",
        "score",
        "themes_json",
        "urgency",
        "uploaded_at",
        "analyzed_at",
    } <= set(columns)
    assert columns["score"]["type"] == "REAL"
    assert "BETWEEN 1 AND 5" not in table_sql
    assert "idx_reviews_analyzed_at" in index_names


def test_init_db_rebuilds_legacy_skeleton_database(tmp_path):
    path = tmp_path / "legacy.db"
    conn = sqlite3.connect(path)
    try:
        conn.executescript(
            """
            CREATE TABLE batches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                source_type TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
            );
            CREATE TABLE reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_id INTEGER NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
                position INTEGER NOT NULL,
                review_text TEXT NOT NULL,
                sentiment TEXT,
                score INTEGER CHECK (score BETWEEN 1 AND 5),
                themes_json TEXT,
                urgency TEXT,
                analyzed_at TEXT
            );
            INSERT INTO batches (created_at, source_type) VALUES ('2026-01-01', 'csv');
            INSERT INTO reviews (batch_id, position, review_text)
            VALUES (1, 0, 'Legacy review text');
            """
        )
        conn.commit()
    finally:
        conn.close()

    db.init_db(path)

    conn = db.connect(path)
    try:
        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        columns = {
            row["name"]: row for row in conn.execute("PRAGMA table_info(reviews)")
        }
        count = conn.execute("SELECT COUNT(*) AS n FROM reviews").fetchone()["n"]
    finally:
        conn.close()

    assert "reviews" in tables
    assert "batches" not in tables
    assert "batch_id" not in columns and "review_text" not in columns
    assert {"review_id", "text", "score", "themes_json", "analyzed_at"} <= set(columns)
    assert columns["score"]["type"] == "REAL"
    assert count == 0


def test_sample_csv_has_20_unique_contract_reviews():
    csv_path = ROOT / "data" / "sample_reviews.csv"
    with csv_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == ["review_id", "text"]
        rows = list(reader)

    assert len(rows) == 20
    ids = [row["review_id"] for row in rows]
    texts = [row["text"] for row in rows]
    assert all(review_id.strip() for review_id in ids)
    assert all(text.strip() for text in texts)
    assert len(set(ids)) == 20
    assert len(set(texts)) == 20
