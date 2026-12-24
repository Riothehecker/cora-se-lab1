"""Smoke tests for the step 2 skeleton: app, schema and sample data."""

import csv
from pathlib import Path

import app as app_module
import db

ROOT = Path(__file__).resolve().parents[1]


def make_client(tmp_path):
    flask_app = app_module.create_app(
        {"TESTING": True, "DATABASE": str(tmp_path / "test.db")}
    )
    return flask_app.test_client()


def test_health_endpoint(tmp_path):
    client = make_client(tmp_path)
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json() == {
        "ok": True,
        "data": {"status": "ok", "service": "CORA"},
    }


def test_index_page_renders(tmp_path):
    client = make_client(tmp_path)
    response = client.get("/")
    assert response.status_code == 200
    assert b"CORA" in response.data
    assert b"dashboard.js" in response.data


def test_database_schema_is_created(tmp_path):
    path = tmp_path / "test.db"
    db.init_db(path)
    conn = db.connect(path)
    try:
        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    finally:
        conn.close()

    assert {"batches", "reviews"} <= tables


def test_sample_csv_has_20_unique_reviews():
    csv_path = ROOT / "data" / "sample_reviews.csv"
    with csv_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == ["review_text"]
        rows = list(reader)

    assert len(rows) == 20
    assert all(row["review_text"].strip() for row in rows)
    assert len({row["review_text"] for row in rows}) == 20
