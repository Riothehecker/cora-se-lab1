"""Offline route tests for CORA's Step 2 JSON API.

Every Gemini call is mocked. Tests use temporary SQLite databases created
through the ``make_app`` fixture and never touch ``data/cora.db`` or the network.
"""

from __future__ import annotations

import io
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

import analysis
import db

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_CSV = ROOT / "data" / "sample_reviews.csv"
FAKE_KEY = "fake-route-test-key-not-real-0001"
EXACT_RESULT_KEYS = [
    "review_id",
    "text",
    "sentiment",
    "score",
    "themes",
    "urgency",
]
ZERO_RESULTS = {
    "summary": {
        "positive": 0,
        "neutral": 0,
        "negative": 0,
        "avg_score": 0.0,
    },
    "reviews": [],
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_result(review: dict[str, str], **overrides: Any) -> dict[str, Any]:
    item: dict[str, Any] = {
        "review_id": review["review_id"],
        "text": review["text"],
        "sentiment": "positive",
        "score": 0.8,
        "themes": ["delivery"],
        "urgency": "low",
    }
    item.update(overrides)
    return item


def default_results(reviews: list[dict[str, str]]) -> list[dict[str, Any]]:
    styles = [
        ("positive", 0.8, ["delivery", "packaging"], "low"),
        ("neutral", 0.0, ["pricing"], "medium"),
        ("negative", -0.6, ["refund", "support"], "high"),
    ]
    return [
        make_result(
            review,
            sentiment=styles[index % 3][0],
            score=styles[index % 3][1],
            themes=list(styles[index % 3][2]),
            urgency=styles[index % 3][3],
        )
        for index, review in enumerate(reviews)
    ]


def post_json(client, payload: Any):
    return client.post(
        "/api/reviews",
        data=json.dumps(payload),
        content_type="application/json",
    )


def post_csv(
    client,
    content: str | bytes,
    *,
    filename: str = "reviews.csv",
    field: str = "file",
):
    raw = content.encode("utf-8") if isinstance(content, str) else content
    return client.post(
        "/api/reviews",
        data={field: (io.BytesIO(raw), filename)},
        content_type="multipart/form-data",
    )


def assert_json_error(response, status: int) -> str:
    assert response.status_code == status, response.get_data(as_text=True)
    assert response.is_json, response.content_type
    payload = response.get_json()
    assert isinstance(payload, dict) and set(payload.keys()) == {"error"}, payload
    message = payload["error"]
    assert isinstance(message, str) and message.strip()
    return message


def install_fake_analysis(monkeypatch: pytest.MonkeyPatch, behavior) -> list[list[dict[str, str]]]:
    calls: list[list[dict[str, str]]] = []

    def fake_analyze(reviews):
        snapshot = [dict(review) for review in reviews]
        calls.append(snapshot)
        return behavior(snapshot)

    monkeypatch.setattr(analysis, "analyze_reviews", fake_analyze)
    return calls


def db_rows(db_path: str) -> list[dict[str, Any]]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in conn.execute("SELECT * FROM reviews ORDER BY id ASC")]
    finally:
        conn.close()


def assert_all_pending(db_path: str) -> None:
    for row in db_rows(db_path):
        assert row["sentiment"] is None
        assert row["score"] is None
        assert row["themes_json"] is None
        assert row["urgency"] is None
        assert row["analyzed_at"] is None


# ---------------------------------------------------------------------------
# Intake, analysis and results happy paths
# ---------------------------------------------------------------------------


def test_json_upload_persists_unprocessed_rows_without_analyzing(client, db_path):
    reviews = [
        {"review_id": "R1", "text": "Fast delivery and lovely packaging."},
        {"review_id": "R2", "text": "My refund is still missing."},
    ]

    response = post_json(client, reviews)

    assert response.status_code == 201
    payload = response.get_json()
    assert payload == {"count": 2}
    assert list(payload.keys()) == ["count"]

    rows = db_rows(db_path)
    assert [(row["review_id"], row["text"]) for row in rows] == [
        (review["review_id"], review["text"]) for review in reviews
    ]
    assert all(isinstance(row["uploaded_at"], str) and row["uploaded_at"] for row in rows)
    assert_all_pending(db_path)

    # Pending reviews are not exposed as analysed results yet.
    assert client.get("/api/results").get_json() == ZERO_RESULTS


def test_json_upload_analyze_and_results_end_to_end(client, db_path, monkeypatch):
    reviews = [
        {"review_id": "R1", "text": "Fast delivery, lovely packaging."},
        {"review_id": "R2", "text": "The price is fair."},
        {"review_id": "R3", "text": "My refund is still missing."},
    ]
    expected = [
        make_result(
            reviews[0],
            sentiment="positive",
            score=0.9,
            themes=["delivery", "packaging"],
            urgency="low",
        ),
        make_result(
            reviews[1],
            sentiment="neutral",
            score=0.0,
            themes=["pricing"],
            urgency="medium",
        ),
        make_result(
            reviews[2],
            sentiment="negative",
            score=-0.75,
            themes=["refund"],
            urgency="high",
        ),
    ]

    assert post_json(client, reviews).status_code == 201

    # Return results in a different order; storage and results must follow upload order.
    calls = install_fake_analysis(
        monkeypatch, lambda pending: list(reversed(expected))
    )

    response = client.post("/api/analyze")

    assert response.status_code == 200
    assert response.get_json() == {"processed": 3}
    assert list(response.get_json().keys()) == ["processed"]
    assert calls == [reviews]

    rows = db_rows(db_path)
    assert [row["review_id"] for row in rows] == ["R1", "R2", "R3"]
    for row, result in zip(rows, expected):
        assert row["text"] == result["text"]
        assert row["sentiment"] == result["sentiment"]
        assert row["score"] == pytest.approx(float(result["score"]))
        assert isinstance(row["score"], float)
        assert isinstance(row["themes_json"], str)
        assert json.loads(row["themes_json"]) == result["themes"]
        assert row["urgency"] == result["urgency"]
        assert isinstance(row["analyzed_at"], str) and row["analyzed_at"]

    response = client.get("/api/results")

    assert response.status_code == 200
    assert response.is_json
    payload = response.get_json()
    assert payload == {
        "summary": {
            "positive": 1,
            "neutral": 1,
            "negative": 1,
            "avg_score": 0.05,
        },
        "reviews": expected,
    }
    assert list(payload.keys()) == ["summary", "reviews"]
    assert set(payload["summary"].keys()) == {
        "positive",
        "neutral",
        "negative",
        "avg_score",
    }
    assert isinstance(payload["summary"]["avg_score"], (int, float))
    assert isinstance(payload["summary"]["avg_score"], bool) is False
    for item in payload["reviews"]:
        assert list(item.keys()) == EXACT_RESULT_KEYS
        assert isinstance(item["themes"], list)
        assert all(isinstance(theme, str) for theme in item["themes"])
        assert isinstance(item["score"], float)
        assert -1.0 <= item["score"] <= 1.0


def test_csv_upload_accepts_bom_crlf_quotes_commas_and_embedded_newlines(client, db_path):
    content = (
        "\ufeffreview_id,text\r\n"
        'R1,"Great product, fast delivery"\r\n'
        'R2,"Line one\nLine two"\r\n'
    ).encode("utf-8")

    response = post_csv(client, content)

    assert response.status_code == 201
    assert response.get_json() == {"count": 2}
    rows = db_rows(db_path)
    assert [(row["review_id"], row["text"]) for row in rows] == [
        ("R1", "Great product, fast delivery"),
        ("R2", "Line one\nLine two"),
    ]
    assert_all_pending(db_path)


def test_sample_csv_upload_and_mocked_analyze_end_to_end(client, db_path, monkeypatch):
    response = post_csv(
        client,
        SAMPLE_CSV.read_bytes(),
        filename="sample_reviews.csv",
    )
    assert response.status_code == 201
    assert response.get_json() == {"count": 20}

    pending = db.get_pending_reviews(db_path)
    assert len(pending) == 20
    assert [review["review_id"] for review in pending] == [
        f"R{index:03d}" for index in range(1, 21)
    ]
    assert all(set(review.keys()) == {"review_id", "text"} for review in pending)

    expected = default_results(pending)
    calls = install_fake_analysis(monkeypatch, default_results)

    response = client.post("/api/analyze")
    assert response.status_code == 200
    assert response.get_json() == {"processed": 20}
    assert calls == [pending]

    response = client.get("/api/results")
    assert response.status_code == 200
    payload = response.get_json()
    assert list(payload.keys()) == ["summary", "reviews"]
    assert payload["summary"] == analysis.summarize(expected)
    assert payload["reviews"] == expected
    assert len(payload["reviews"]) == 20
    assert all(list(item.keys()) == EXACT_RESULT_KEYS for item in payload["reviews"])

    rows = db_rows(db_path)
    assert len(rows) == 20
    assert all(row["analyzed_at"] for row in rows)
    assert all(row["uploaded_at"] for row in rows)


def test_analyze_processes_only_pending_reviews_and_zero_when_none_left(
    client, db_path, monkeypatch
):
    batch_a = [
        {"review_id": "A1", "text": "Fast delivery."},
        {"review_id": "A2", "text": "Refund missing."},
    ]
    batch_b = [{"review_id": "B1", "text": "Price is fair."}]
    styles = {
        "A1": ("positive", 0.5, ["delivery"], "low"),
        "A2": ("negative", -0.5, ["refund"], "high"),
        "B1": ("neutral", 0.0, ["pricing"], "medium"),
    }

    def fake_analyze(pending):
        return [
            make_result(
                review,
                sentiment=styles[review["review_id"]][0],
                score=styles[review["review_id"]][1],
                themes=list(styles[review["review_id"]][2]),
                urgency=styles[review["review_id"]][3],
            )
            for review in pending
        ]

    calls = install_fake_analysis(monkeypatch, fake_analyze)

    assert post_json(client, batch_a).status_code == 201
    response = client.post("/api/analyze")
    assert response.status_code == 200
    assert response.get_json() == {"processed": 2}
    assert calls == [batch_a]

    assert post_json(client, batch_b).status_code == 201
    response = client.post("/api/analyze")
    assert response.status_code == 200
    assert response.get_json() == {"processed": 1}
    assert calls == [batch_a, batch_b]

    # Everything is analysed: the pipeline is not called again.
    response = client.post("/api/analyze")
    assert response.status_code == 200
    assert response.get_json() == {"processed": 0}
    assert len(calls) == 2

    payload = client.get("/api/results").get_json()
    assert [item["review_id"] for item in payload["reviews"]] == ["A1", "A2", "B1"]
    assert payload["summary"] == {
        "positive": 1,
        "neutral": 1,
        "negative": 1,
        "avg_score": 0.0,
    }
    assert len(db_rows(db_path)) == 3
    assert db.get_pending_reviews(db_path) == []


def test_analyze_on_empty_database_returns_zero_without_calling_pipeline(client, monkeypatch):
    def should_not_be_called(pending):
        raise AssertionError("analysis.analyze_reviews must not run with no pending reviews")

    calls = install_fake_analysis(monkeypatch, should_not_be_called)

    response = client.post("/api/analyze")

    assert response.status_code == 200
    assert response.get_json() == {"processed": 0}
    assert calls == []


def test_results_zero_state_exact_shape(client):
    response = client.get("/api/results")

    assert response.status_code == 200
    assert response.is_json
    assert response.get_json() == ZERO_RESULTS
    payload = response.get_json()
    assert list(payload.keys()) == ["summary", "reviews"]
    assert list(payload["summary"].keys()) == [
        "positive",
        "neutral",
        "negative",
        "avg_score",
    ]
    assert isinstance(payload["summary"]["avg_score"], (int, float))
    assert isinstance(payload["summary"]["avg_score"], bool) is False
    assert payload["summary"]["avg_score"] == 0


def test_results_summary_math_counts_and_average(client, monkeypatch):
    reviews = [
        {"review_id": "R1", "text": "Excellent."},
        {"review_id": "R2", "text": "Very good."},
        {"review_id": "R3", "text": "It is okay."},
        {"review_id": "R4", "text": "Slow support."},
        {"review_id": "R5", "text": "Broken item and no refund."},
    ]
    styles = [
        ("positive", 1.0),
        ("positive", 0.8),
        ("neutral", 0.0),
        ("negative", -0.4),
        ("negative", -0.9),
    ]
    expected = [
        make_result(review, sentiment=style[0], score=style[1])
        for review, style in zip(reviews, styles)
    ]

    assert post_json(client, reviews).status_code == 201
    install_fake_analysis(monkeypatch, lambda pending: expected)
    assert client.post("/api/analyze").status_code == 200

    payload = client.get("/api/results").get_json()

    assert payload["summary"] == {
        "positive": 2,
        "neutral": 1,
        "negative": 2,
        "avg_score": 0.1,
    }
    assert payload["summary"] == analysis.summarize(expected)
    assert [item["score"] for item in payload["reviews"]] == [1.0, 0.8, 0.0, -0.4, -0.9]
    assert [item["sentiment"] for item in payload["reviews"]] == [
        "positive",
        "positive",
        "neutral",
        "negative",
        "negative",
    ]


# ---------------------------------------------------------------------------
# Intake validation: JSON
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        "",
        "   ",
        "not json at all",
        '[{"review_id": "R1", "text": "unterminated',
        "[",
        '{"review_id": "R1", "text": "Hello"}',
        '"just a string"',
        "123",
        "null",
        "true",
        "[]",
    ],
)
def test_json_intake_rejects_empty_malformed_and_non_list_bodies(client, db_path, body):
    response = client.post("/api/reviews", data=body, content_type="application/json")

    assert_json_error(response, 400)
    assert db_rows(db_path) == []


INVALID_JSON_PAYLOADS = [
    "not-a-list",
    ["not an object"],
    [42],
    [None],
    [[]],
    [{}],
    [{"text": "Missing id"}],
    [{"review_id": "R1"}],
    [{"review_id": "", "text": "Empty id"}],
    [{"review_id": "   ", "text": "Whitespace id"}],
    [{"review_id": 123, "text": "Numeric id"}],
    [{"review_id": None, "text": "Null id"}],
    [{"review_id": "R1", "text": ""}],
    [{"review_id": "R1", "text": "   \n\t "}],
    [{"review_id": "R1", "text": None}],
    [{"review_id": "R1", "text": 123}],
    [{"review_id": "R1", "text": ["list"]}],
]


def test_json_intake_rejects_invalid_review_fields_without_partial_inserts(client, db_path):
    for payload in INVALID_JSON_PAYLOADS:
        response = post_json(client, payload)
        assert_json_error(response, 400)
        assert db_rows(db_path) == [], payload

    partial_batches = [
        [
            {"review_id": "R1", "text": "Valid first row."},
            {"review_id": "R2", "text": "   "},
        ],
        [
            {"review_id": "R1", "text": "Valid first row."},
            {"review_id": "R2"},
        ],
        [
            {"review_id": "R1", "text": "Valid first row."},
            "not an object",
        ],
        [
            {"review_id": "R1", "text": "Valid first row."},
            {"review_id": "R1", "text": "Duplicate id."},
        ],
    ]
    for payload in partial_batches:
        response = post_json(client, payload)
        assert_json_error(response, 400)
        assert db_rows(db_path) == []


@pytest.mark.parametrize(
    "payload",
    [
        [
            {"review_id": "R1", "text": "First copy."},
            {"review_id": "R1", "text": "Second copy."},
        ],
        [
            {"review_id": "R1", "text": "First copy."},
            {"review_id": "R1", "text": "Second copy."},
            {"review_id": "R2", "text": "Valid."},
        ],
    ],
)
def test_json_intake_duplicate_review_id_is_clear_and_inserts_nothing(
    client, db_path, payload
):
    response = post_json(client, payload)

    message = assert_json_error(response, 400)
    assert "duplicate" in message.lower()
    assert "r1" in message.lower()
    assert db_rows(db_path) == []


def test_duplicate_review_id_across_uploads_is_rejected_atomically(client, db_path, monkeypatch):
    first = [
        {"review_id": "R1", "text": "First review."},
        {"review_id": "R2", "text": "Second review."},
    ]
    assert post_json(client, first).get_json() == {"count": 2}

    duplicate = [
        {"review_id": "R3", "text": "New review."},
        {"review_id": "R2", "text": "Duplicate of existing."},
    ]
    response = post_json(client, duplicate)

    message = assert_json_error(response, 400)
    assert "already exists" in message.lower()
    assert [row["review_id"] for row in db_rows(db_path)] == ["R1", "R2"]

    install_fake_analysis(monkeypatch, default_results)
    assert client.post("/api/analyze").get_json() == {"processed": 2}

    # Re-uploading an already-analysed review ID is also rejected and changes nothing.
    response = post_json(client, [{"review_id": "R1", "text": "Changed text."}])
    assert_json_error(response, 400)
    payload = client.get("/api/results").get_json()
    assert [item["review_id"] for item in payload["reviews"]] == ["R1", "R2"]
    assert payload["reviews"][0]["text"] == "First review."


# ---------------------------------------------------------------------------
# Intake validation: CSV and multipart
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("content", "expected_fragment"),
    [
        pytest.param(b"", "empty", id="empty-bytes"),
        pytest.param(b"   \n", "empty", id="whitespace-only"),
        pytest.param("review_id,text\n", "at least one", id="header-only"),
        pytest.param("id,text\nR1,Hello\n", "header", id="wrong-header"),
        pytest.param(
            "review_id,review_text\nR1,Hello\n", "header", id="old-skeleton-header"
        ),
        pytest.param(
            "review_id,text,extra\nR1,Hello,Extra\n", "header", id="extra-header-column"
        ),
        pytest.param("review_id, text\nR1,Hello\n", "header", id="header-with-space"),
        pytest.param("text,review_id\nHello,R1\n", "header", id="swapped-header"),
        pytest.param(b"review_id,text\nR1,\xff\xfe\n", "utf-8", id="invalid-utf8"),
        pytest.param(
            "review_id,text\nR1,Hello\nR2,Hello,Extra\n",
            "exactly two columns",
            id="row-too-many-columns",
        ),
        pytest.param(
            "review_id,text\nR1,Hello\nR2\n", "text", id="row-missing-text-column"
        ),
        pytest.param("review_id,text\n,Hello\n", "review_id", id="empty-review-id"),
        pytest.param("review_id,text\n   ,Hello\n", "review_id", id="whitespace-review-id"),
        pytest.param("review_id,text\nR1,   \n", "text", id="whitespace-text"),
        pytest.param("review_id,text\nR1,\n", "text", id="empty-text"),
        pytest.param(
            "review_id,text\nR1,First\nR1,Second\n", "duplicate", id="duplicate-id"
        ),
        pytest.param(
            "review_id,text\nR1,Valid first\nR2,   \n",
            "text",
            id="partial-batch-invalid-second",
        ),
        pytest.param(
            "review_id,text\nR1,Valid first\n,Second\n",
            "review_id",
            id="partial-batch-missing-id-second",
        ),
        pytest.param(
            "review_id,text\nR1,Valid first\nR1,Duplicate second\n",
            "duplicate",
            id="partial-batch-duplicate-second",
        ),
    ],
)
def test_csv_intake_validation_errors_leave_no_rows(
    client, db_path, content, expected_fragment
):
    response = post_csv(client, content)

    message = assert_json_error(response, 400)
    assert expected_fragment in message.lower(), message
    assert db_rows(db_path) == []


def test_multipart_missing_file_or_wrong_field_is_rejected(client, db_path):
    response = client.post("/api/reviews", data={}, content_type="multipart/form-data")
    message = assert_json_error(response, 400)
    assert "file" in message.lower()

    response = client.post(
        "/api/reviews",
        data={"reviews": (io.BytesIO(b"review_id,text\nR1,Hello\n"), "reviews.csv")},
        content_type="multipart/form-data",
    )
    message = assert_json_error(response, 400)
    assert "file" in message.lower()

    response = client.post(
        "/api/reviews",
        data={"file": (io.BytesIO(b"review_id,text\nR1,Hello\n"), "")},
        content_type="multipart/form-data",
    )
    assert_json_error(response, 400)
    assert db_rows(db_path) == []


def test_raw_body_must_be_utf8_json_list(client, db_path):
    cases = [
        {},
        {"data": b"", "content_type": "application/json"},
        {"data": b"   ", "content_type": "application/json"},
        {"data": b"{}", "content_type": "application/json"},
        {"data": b"\xff\xfe", "content_type": "application/json"},
        {"data": "review_id,text\nR1,Hello\n", "content_type": "application/json"},
        {"data": "review_id,text\nR1,Hello\n", "content_type": "text/csv"},
        {"data": "review_id,text\nR1,Hello\n", "content_type": "text/plain"},
    ]
    for kwargs in cases:
        response = client.post("/api/reviews", **kwargs)
        assert_json_error(response, 400)
        assert db_rows(db_path) == []


# ---------------------------------------------------------------------------
# Configured upload size and batch count limits
# ---------------------------------------------------------------------------


def test_upload_size_limit_derived_from_max_upload_mb(make_app):
    client = make_app(MAX_UPLOAD_MB=1).test_client()
    db_file = client.application.config["DATABASE"]
    assert client.application.config["MAX_CONTENT_LENGTH"] == 1024 * 1024

    payload = [{"review_id": "R1", "text": "x" * (1024 * 1024 + 100)}]
    response = post_json(client, payload)
    message = assert_json_error(response, 400)
    assert "too large" in message.lower()
    assert db_rows(db_file) == []

    response = post_csv(
        client, "review_id,text\nR1," + ("x" * (1024 * 1024)) + "\n"
    )
    message = assert_json_error(response, 400)
    assert "too large" in message.lower()
    assert db_rows(db_file) == []


def test_small_content_length_override_rejects_oversize_uploads(make_app):
    client = make_app(MAX_CONTENT_LENGTH=240).test_client()
    db_file = client.application.config["DATABASE"]

    response = post_json(client, [{"review_id": "R1", "text": "x" * 300}])
    message = assert_json_error(response, 400)
    assert "too large" in message.lower()

    response = post_csv(client, "review_id,text\nR1," + ("x" * 300) + "\n")
    message = assert_json_error(response, 400)
    assert "too large" in message.lower()
    assert db_rows(db_file) == []

    # A request within the configured limit still succeeds.
    response = post_json(client, [{"review_id": "R2", "text": "Short review."}])
    assert response.status_code == 201
    assert response.get_json() == {"count": 1}


def test_csv_upload_above_500kb_within_one_mb_limit_is_accepted(make_app):
    client = make_app(MAX_UPLOAD_MB=1).test_client()
    text = "x" * 600_000
    raw = f"review_id,text\nR1,{text}\n".encode("utf-8")
    assert len(raw) < 1024 * 1024

    response = post_csv(client, raw)

    assert response.status_code == 201, response.get_data(as_text=True)
    assert response.get_json() == {"count": 1}
    rows = db_rows(client.application.config["DATABASE"])
    assert len(rows) == 1
    assert rows[0]["text"] == text


def test_review_count_limit_from_config_applies_to_json_and_csv(make_app):
    client = make_app(MAX_REVIEWS_PER_BATCH=2).test_client()
    db_file = client.application.config["DATABASE"]
    three = [
        {"review_id": f"R{index}", "text": f"Review number {index}."}
        for index in (1, 2, 3)
    ]

    response = post_json(client, three)
    message = assert_json_error(response, 400)
    assert "maximum" in message.lower() and "2" in message
    assert db_rows(db_file) == []

    csv_three = "review_id,text\n" + "\n".join(
        f"R{index},Review number {index}." for index in (1, 2, 3)
    ) + "\n"
    response = post_csv(client, csv_three)
    message = assert_json_error(response, 400)
    assert "maximum" in message.lower() and "2" in message
    assert db_rows(db_file) == []

    # At the limit is accepted.
    response = post_json(client, three[:2])
    assert response.status_code == 201
    assert response.get_json() == {"count": 2}
    assert [row["review_id"] for row in db_rows(db_file)] == ["R1", "R2"]


# ---------------------------------------------------------------------------
# Analysis failures and atomic storage
# ---------------------------------------------------------------------------


def test_analyze_pipeline_error_returns_500_json_and_leaves_rows_pending(
    client, db_path, monkeypatch
):
    reviews = [
        {"review_id": "R1", "text": "Fast delivery."},
        {"review_id": "R2", "text": "Refund missing."},
    ]
    assert post_json(client, reviews).status_code == 201

    def fail(pending):
        raise analysis.AnalysisError(
            "API_TIMEOUT", "Gemini API request timed out after 60 seconds."
        )

    calls = install_fake_analysis(monkeypatch, fail)
    response = client.post("/api/analyze")

    message = assert_json_error(response, 500)
    assert "timed out" in message
    assert calls == [reviews]
    assert [row["review_id"] for row in db_rows(db_path)] == ["R1", "R2"]
    assert db_rows(db_path)[0]["text"] == "Fast delivery."
    assert db_rows(db_path)[1]["text"] == "Refund missing."
    assert_all_pending(db_path)
    assert client.get("/api/results").get_json() == ZERO_RESULTS

    # A later successful retry analyses the same pending rows.
    install_fake_analysis(monkeypatch, default_results)
    response = client.post("/api/analyze")
    assert response.status_code == 200
    assert response.get_json() == {"processed": 2}
    assert len(client.get("/api/results").get_json()["reviews"]) == 2


@pytest.mark.parametrize(
    ("code", "message"),
    [
        ("MISSING_API_KEY", "GEMINI_API_KEY is not set. Add it to .env."),
        ("API_ERROR", "Gemini API request failed with HTTP 500."),
        ("API_RESPONSE", "Gemini response contained no candidates."),
        ("INVALID_JSON", "Gemini returned malformed JSON."),
        ("VALIDATION_ERROR", "reviews[0].score must be between -1 and 1 inclusive."),
    ],
)
def test_analyze_surfaces_pipeline_analysis_errors_as_500_json(
    client, db_path, monkeypatch, code, message
):
    reviews = [{"review_id": "R1", "text": "A review."}]
    assert post_json(client, reviews).status_code == 201
    install_fake_analysis(
        monkeypatch, lambda pending: (_ for _ in ()).throw(analysis.AnalysisError(code, message))
    )

    response = client.post("/api/analyze")

    returned = assert_json_error(response, 500)
    assert returned == message
    assert_all_pending(db_path)


def test_analyze_redacts_api_key_from_pipeline_and_unexpected_errors(
    client, db_path, monkeypatch
):
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    reviews = [{"review_id": "R1", "text": "A review."}]
    assert post_json(client, reviews).status_code == 201

    def fail_analysis(pending):
        raise analysis.AnalysisError(
            "API_ERROR", f"Gemini API request failed with key {FAKE_KEY}."
        )

    install_fake_analysis(monkeypatch, fail_analysis)
    response = client.post("/api/analyze")
    message = assert_json_error(response, 500)
    assert FAKE_KEY not in response.get_data(as_text=True)
    assert "[REDACTED]" in message
    assert_all_pending(db_path)

    def fail_unexpected(pending):
        raise RuntimeError(f"upstream failed?key={FAKE_KEY}&x=1")

    install_fake_analysis(monkeypatch, fail_unexpected)
    response = client.post("/api/analyze")
    message = assert_json_error(response, 500)
    body = response.get_data(as_text=True)
    assert FAKE_KEY not in body
    assert "[REDACTED]" in message
    assert message.startswith("Analysis failed:")
    assert_all_pending(db_path)
    assert client.get("/api/results").get_json() == ZERO_RESULTS


BAD_PIPELINE_OUTPUTS = [
    ("missing_result", lambda p: [make_result(p[0])]),
    (
        "extra_result",
        lambda p: [
            make_result(p[0]),
            make_result(p[1]),
            make_result({"review_id": "R3", "text": "Extra review."}),
        ],
    ),
    ("duplicate_result", lambda p: [make_result(p[0]), make_result(p[0])]),
    (
        "unknown_review_id",
        lambda p: [make_result(p[0]), make_result(p[1], review_id="R999")],
    ),
    ("wrong_text", lambda p: [make_result(p[0]), make_result(p[1], text="Rewritten.")]),
    (
        "missing_key",
        lambda p: [
            make_result(p[0]),
            {k: v for k, v in make_result(p[1]).items() if k != "urgency"},
        ],
    ),
    ("extra_key", lambda p: [make_result(p[0]), make_result(p[1], confidence=0.99)]),
    ("score_above_one", lambda p: [make_result(p[0]), make_result(p[1], score=1.01)]),
    (
        "score_below_minus_one",
        lambda p: [make_result(p[0]), make_result(p[1], score=-1.01)],
    ),
    ("score_bool", lambda p: [make_result(p[0]), make_result(p[1], score=True)]),
    ("score_string", lambda p: [make_result(p[0]), make_result(p[1], score="0.5")]),
    ("score_nan", lambda p: [make_result(p[0]), make_result(p[1], score=float("nan"))]),
    ("bad_sentiment", lambda p: [make_result(p[0]), make_result(p[1], sentiment="mixed")]),
    ("bad_urgency", lambda p: [make_result(p[0]), make_result(p[1], urgency="critical")]),
    ("themes_not_list", lambda p: [make_result(p[0]), make_result(p[1], themes="refund")]),
    ("themes_empty_list", lambda p: [make_result(p[0]), make_result(p[1], themes=[])]),
    (
        "themes_empty_string",
        lambda p: [make_result(p[0]), make_result(p[1], themes=["refund", ""])],
    ),
    ("none_results", lambda p: None),
    ("dict_results", lambda p: {"reviews": [make_result(r) for r in p]}),
    ("non_object_result", lambda p: [make_result(p[0]), "not an object"]),
]


@pytest.mark.parametrize(
    ("name", "build_output"),
    BAD_PIPELINE_OUTPUTS,
    ids=[name for name, _ in BAD_PIPELINE_OUTPUTS],
)
def test_analyze_invalid_pipeline_output_returns_500_and_saves_nothing(
    client, db_path, monkeypatch, name, build_output
):
    reviews = [
        {"review_id": "R1", "text": "First review."},
        {"review_id": "R2", "text": "Second review."},
    ]
    assert post_json(client, reviews).status_code == 201
    install_fake_analysis(monkeypatch, lambda pending: build_output(pending))

    response = client.post("/api/analyze")

    message = assert_json_error(response, 500)
    assert "invalid results" in message.lower()
    rows = db_rows(db_path)
    assert len(rows) == 2
    assert_all_pending(db_path)
    assert client.get("/api/results").get_json() == ZERO_RESULTS


def test_save_analysis_results_rolls_back_when_any_update_misses(flask_app, db_path):
    reviews = [
        {"review_id": "R1", "text": "First review."},
        {"review_id": "R2", "text": "Second review."},
    ]
    db.insert_reviews(db_path, reviews)
    rows = db.validate_analysis_results(
        [make_result(reviews[0]), make_result(reviews[1])], reviews
    )
    assert [row["review_id"] for row in rows] == ["R1", "R2"]

    # Tamper after validation so the second UPDATE matches no pending row.
    rows[1] = dict(rows[1], review_id="R404")
    with pytest.raises(db.ResultValidationError):
        db.save_analysis_results(db_path, rows)

    assert db.get_pending_reviews(db_path) == reviews
    assert db.get_analyzed_results(db_path) == []
    assert_all_pending(db_path)


def test_database_constraints_enforce_contract_ranges(flask_app, db_path):
    db.insert_reviews(
        db_path,
        [
            {"review_id": "R1", "text": "First review."},
            {"review_id": "R2", "text": "Second review."},
        ],
    )
    conn = db.connect(db_path)
    try:
        bad_updates = [
            ("positive", 1.01, '["delivery"]', "low", "2026-01-01T00:00:00Z"),
            ("positive", -1.01, '["delivery"]', "low", "2026-01-01T00:00:00Z"),
            ("mixed", 0.5, '["delivery"]', "low", "2026-01-01T00:00:00Z"),
            ("positive", 0.5, '["delivery"]', "critical", "2026-01-01T00:00:00Z"),
            ("positive", 0.5, '["delivery"]', "low", None),
            (None, None, None, None, "2026-01-01T00:00:00Z"),
            ("positive", 0.5, None, "low", "2026-01-01T00:00:00Z"),
            ("positive", 0.5, '["delivery"]', None, "2026-01-01T00:00:00Z"),
            ("positive", 0.5, "not json", "low", "2026-01-01T00:00:00Z"),
            ("positive", 0.5, '{"theme": "delivery"}', "low", "2026-01-01T00:00:00Z"),
            ("positive", 0.5, "[]", "low", "2026-01-01T00:00:00Z"),
        ]
        for values in bad_updates:
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    UPDATE reviews
                       SET sentiment = ?, score = ?, themes_json = ?,
                           urgency = ?, analyzed_at = ?
                     WHERE review_id = 'R1'
                    """,
                    values,
                )
            conn.rollback()

        row = conn.execute(
            "SELECT * FROM reviews WHERE review_id = 'R1'"
        ).fetchone()
        assert row["sentiment"] is None
        assert row["score"] is None
        assert row["themes_json"] is None
        assert row["urgency"] is None
        assert row["analyzed_at"] is None
    finally:
        conn.close()

    saved = db.save_analysis_results(
        db_path,
        [
            {
                "review_id": "R1",
                "text": "First review.",
                "sentiment": "negative",
                "score": -1.0,
                "themes": ["refund"],
                "urgency": "high",
            },
            {
                "review_id": "R2",
                "text": "Second review.",
                "sentiment": "positive",
                "score": 1.0,
                "themes": ["delivery"],
                "urgency": "low",
            },
        ],
    )
    assert saved == 2
    results = db.get_analyzed_results(db_path)
    assert [item["score"] for item in results] == [-1.0, 1.0]
    assert [item["sentiment"] for item in results] == ["negative", "positive"]


# ---------------------------------------------------------------------------
# API error shape and unexpected backend failures
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/unknown"),
        ("get", "/api/reviews"),
        ("post", "/api/results"),
        ("post", "/api/health"),
        ("delete", "/api/reviews"),
        ("put", "/api/analyze"),
    ],
)
def test_unknown_api_routes_and_wrong_methods_return_json_400(client, method, path):
    response = getattr(client, method)(path)

    assert_json_error(response, 400)


def test_results_database_error_returns_json_500(client, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("database file is unreadable")

    monkeypatch.setattr(db, "get_analyzed_results", boom)
    response = client.get("/api/results")

    message = assert_json_error(response, 500)
    assert "results" in message.lower()
    assert "Traceback" not in message


def test_intake_database_error_returns_json_500(client, monkeypatch):
    def boom(*args, **kwargs):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(db, "insert_reviews", boom)
    response = post_json(client, [{"review_id": "R1", "text": "A review."}])

    message = assert_json_error(response, 500)
    assert "database" in message.lower()
    assert "disk I/O" not in message


def test_analyze_pending_load_error_returns_json_500(client, monkeypatch):
    def boom(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(db, "get_pending_reviews", boom)
    response = client.post("/api/analyze")

    message = assert_json_error(response, 500)
    assert "pending" in message.lower()


def test_analyze_save_error_returns_json_500_and_keeps_rows_pending(
    client, db_path, monkeypatch
):
    reviews = [{"review_id": "R1", "text": "Fast delivery."}]
    assert post_json(client, reviews).status_code == 201
    install_fake_analysis(monkeypatch, default_results)
    original_save = db.save_analysis_results

    def boom(*args, **kwargs):
        raise sqlite3.OperationalError("disk full")

    monkeypatch.setattr(db, "save_analysis_results", boom)
    response = client.post("/api/analyze")

    message = assert_json_error(response, 500)
    assert "save analysis results" in message.lower()
    assert_all_pending(db_path)
    assert client.get("/api/results").get_json() == ZERO_RESULTS

    monkeypatch.setattr(db, "save_analysis_results", original_save)
    response = client.post("/api/analyze")
    assert response.status_code == 200
    assert response.get_json() == {"processed": 1}
    assert len(client.get("/api/results").get_json()["reviews"]) == 1
