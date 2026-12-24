"""Offline tests for the CORA Gemini analysis pipeline.

All Gemini HTTP calls are mocked; these tests never touch the network.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest
import requests

import analysis

TEST_KEY = "test-key-not-a-real-secret"
CSV_PATH = Path(__file__).resolve().parents[1] / "data" / "sample_reviews.csv"


class FakeResponse:
    def __init__(self, payload: Any = None, *, status_code: int = 200, json_error: bool = False) -> None:
        self._payload = payload
        self.status_code = status_code
        self._json_error = json_error

    def json(self) -> Any:
        if self._json_error:
            raise ValueError("Response body is not JSON")
        return self._payload


class FakePost:
    def __init__(self, response: FakeResponse | None = None, exc: BaseException | None = None) -> None:
        self.response = response
        self.exc = exc
        self.calls: list[dict[str, Any]] = []

    def __call__(self, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append({"url": url, **kwargs})
        if self.exc is not None:
            raise self.exc
        assert self.response is not None
        return self.response


def gemini_http_response(text: str) -> dict[str, Any]:
    return {
        "candidates": [
            {
                "content": {"role": "model", "parts": [{"text": text}]},
                "finishReason": "STOP",
            }
        ]
    }


def make_analysis(review: dict[str, str], **overrides: Any) -> dict[str, Any]:
    item: dict[str, Any] = {
        "review_id": review["review_id"],
        "text": review["text"],
        "sentiment": "positive",
        "score": 0.8,
        "themes": ["delivery", "packaging"],
        "urgency": "low",
    }
    item.update(overrides)
    return item


def json_payload(items: Any, **top_level: Any) -> str:
    body: dict[str, Any] = {"reviews": items}
    body.update(top_level)
    return json.dumps(body)


@pytest.fixture
def gemini_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Provide a fake key and prevent any real .env from being loaded."""
    monkeypatch.setenv("GEMINI_API_KEY", TEST_KEY)
    monkeypatch.setenv("LLM_MODEL", "gemini-2.5-flash")
    monkeypatch.setattr(analysis, "load_dotenv", lambda *args, **kwargs: False)


@pytest.fixture
def reviews() -> list[dict[str, str]]:
    return [
        {"review_id": "R1", "text": "Fast delivery and lovely packaging."},
        {"review_id": "R2", "text": "My refund is still missing after 14 days."},
    ]


def install_post(monkeypatch: pytest.MonkeyPatch, response: FakeResponse | None = None, exc: BaseException | None = None) -> FakePost:
    fake = FakePost(response=response, exc=exc)
    monkeypatch.setattr(analysis.requests, "post", fake)
    return fake


def run_with_payload(
    monkeypatch: pytest.MonkeyPatch,
    reviews: list[dict[str, str]],
    payload: Any,
) -> list[dict[str, Any]]:
    install_post(monkeypatch, FakeResponse(gemini_http_response(json.dumps(payload))))
    return analysis.analyze_reviews(reviews)


# ---------------------------------------------------------------------------
# Sample data
# ---------------------------------------------------------------------------


def test_sample_reviews_csv_has_exactly_20_unique_reviews() -> None:
    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == ["review_id", "text"]
        rows = list(reader)

    assert len(rows) == 20
    ids = [row["review_id"] for row in rows]
    texts = [row["text"] for row in rows]
    assert all(isinstance(review_id, str) and review_id.strip() for review_id in ids)
    assert len(set(ids)) == 20
    assert all(text.strip() for text in texts)
    assert len({text.strip().lower() for text in texts}) == 20

    loaded = analysis.load_reviews(CSV_PATH)
    assert len(loaded) == 20
    assert all(set(item) == {"review_id", "text"} for item in loaded)


def test_load_reviews_rejects_wrong_header(tmp_path: Path) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text("id,review\n1,Hello\n", encoding="utf-8")
    with pytest.raises(analysis.AnalysisError) as excinfo:
        analysis.load_reviews(bad)
    assert excinfo.value.code == "INVALID_INPUT"
    assert "review_id,text" in excinfo.value.message


def test_load_reviews_rejects_missing_file(tmp_path: Path) -> None:
    with pytest.raises(analysis.AnalysisError) as excinfo:
        analysis.load_reviews(tmp_path / "missing.csv")
    assert excinfo.value.code == "INVALID_INPUT"


def test_input_validation_rejects_duplicate_ids_and_empty_batches(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
) -> None:
    install_post(monkeypatch, exc=AssertionError("network should not be called"))
    with pytest.raises(analysis.AnalysisError) as excinfo:
        analysis.analyze_reviews([])
    assert excinfo.value.code == "INVALID_INPUT"

    duplicate = [
        {"review_id": "R1", "text": "First"},
        {"review_id": "R1", "text": "Second"},
    ]
    with pytest.raises(analysis.AnalysisError) as excinfo:
        analysis.analyze_reviews(duplicate)
    assert excinfo.value.code == "INVALID_INPUT"
    assert "Duplicate review_id" in excinfo.value.message


# ---------------------------------------------------------------------------
# Valid mocked Gemini response
# ---------------------------------------------------------------------------


def test_valid_response_returns_validated_results_in_input_order(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
) -> None:
    expected = [
        make_analysis(reviews[0], sentiment="positive", score=0.9, themes=["delivery", "packaging"], urgency="low"),
        make_analysis(reviews[1], sentiment="negative", score=-0.85, themes=["refund", "support"], urgency="high"),
    ]
    # Gemini returns them reversed; our pipeline must match by ID and restore input order.
    fake = install_post(
        monkeypatch,
        FakeResponse(gemini_http_response(json_payload(list(reversed(expected))))),
    )

    result = analysis.analyze_reviews(reviews)

    assert result == expected
    assert [item["review_id"] for item in result] == ["R1", "R2"]
    assert all(list(item.keys()) == list(analysis.RESULT_KEYS) for item in result)

    assert len(fake.calls) == 1
    call = fake.calls[0]
    assert call["url"] == "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
    assert call["headers"]["x-goog-api-key"] == TEST_KEY
    assert call["timeout"] == analysis.DEFAULT_TIMEOUT_SECONDS
    body = call["json"]
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert body["generationConfig"]["temperature"] == 0
    schema = body["generationConfig"]["responseSchema"]
    item_schema = schema["properties"]["reviews"]["items"]
    assert set(item_schema["required"]) == set(analysis.RESULT_KEYS)
    assert item_schema["properties"]["sentiment"]["enum"] == ["positive", "neutral", "negative"]
    assert item_schema["properties"]["urgency"]["enum"] == ["low", "medium", "high"]
    prompt = body["contents"][0]["parts"][0]["text"]
    assert '"sentiment":"positive|neutral|negative"' in prompt
    assert '"urgency":"low|medium|high"' in prompt
    for review in reviews:
        assert review["review_id"] in prompt
        assert review["text"] in prompt


@pytest.mark.parametrize("score", [-1, 0, 1, 0.0, 0.33, -0.99])
def test_valid_response_accepts_boundary_and_integral_scores(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
    score: float,
) -> None:
    expected = [make_analysis(reviews[0], score=score)]
    result = run_with_payload(
        monkeypatch,
        reviews[:1],
        {"reviews": expected},
    )
    assert result[0]["score"] == float(score)
    assert isinstance(result[0]["score"], float)


def test_summary_counts_and_average(gemini_env: None) -> None:
    results = [
        make_analysis({"review_id": "A", "text": "a"}, sentiment="positive", score=0.8),
        make_analysis({"review_id": "B", "text": "b"}, sentiment="neutral", score=0.0),
        make_analysis({"review_id": "C", "text": "c"}, sentiment="negative", score=-0.5),
    ]
    summary = analysis.summarize(results)
    assert summary == {"positive": 1, "neutral": 1, "negative": 1, "avg_score": 0.1}
    assert analysis.summarize([]) == {"positive": 0, "neutral": 0, "negative": 0, "avg_score": 0.0}


# ---------------------------------------------------------------------------
# Malformed JSON
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    [
        '{"reviews": [',
        "not json at all",
        "",
        "   ",
        '```json\n{"reviews": []}\n```',
        'Here are the results: {"reviews": []}',
    ],
)
def test_malformed_json_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
    raw: str,
) -> None:
    install_post(monkeypatch, FakeResponse(gemini_http_response(raw)))
    with pytest.raises(analysis.AnalysisError) as excinfo:
        analysis.analyze_reviews(reviews)
    assert excinfo.value.code == "INVALID_JSON"


# ---------------------------------------------------------------------------
# Contract validation failures
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad_score", [1.01, -1.01, 2, -50, True, False, "0.5", None, float("nan")])
def test_invalid_score_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
    bad_score: Any,
) -> None:
    item = make_analysis(reviews[0], score=bad_score)
    with pytest.raises(analysis.AnalysisError) as excinfo:
        run_with_payload(monkeypatch, reviews[:1], {"reviews": [item]})
    assert excinfo.value.code == "VALIDATION_ERROR"
    assert "score" in excinfo.value.message


@pytest.mark.parametrize("bad_sentiment", ["mixed", "Positive", "", "happy", None, 1])
def test_invalid_sentiment_enum_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
    bad_sentiment: Any,
) -> None:
    item = make_analysis(reviews[0], sentiment=bad_sentiment)
    with pytest.raises(analysis.AnalysisError) as excinfo:
        run_with_payload(monkeypatch, reviews[:1], {"reviews": [item]})
    assert excinfo.value.code == "VALIDATION_ERROR"
    assert "sentiment" in excinfo.value.message


@pytest.mark.parametrize("bad_urgency", ["critical", "HIGH", "", "urgent", None, 3])
def test_invalid_urgency_enum_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
    bad_urgency: Any,
) -> None:
    item = make_analysis(reviews[0], urgency=bad_urgency)
    with pytest.raises(analysis.AnalysisError) as excinfo:
        run_with_payload(monkeypatch, reviews[:1], {"reviews": [item]})
    assert excinfo.value.code == "VALIDATION_ERROR"
    assert "urgency" in excinfo.value.message


@pytest.mark.parametrize("bad_themes", [[], "delivery", ["delivery", ""], ["delivery", "   "], ["delivery", 3], None])
def test_invalid_themes_are_rejected(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
    bad_themes: Any,
) -> None:
    item = make_analysis(reviews[0], themes=bad_themes)
    with pytest.raises(analysis.AnalysisError) as excinfo:
        run_with_payload(monkeypatch, reviews[:1], {"reviews": [item]})
    assert excinfo.value.code == "VALIDATION_ERROR"
    assert "themes" in excinfo.value.message


def test_text_mismatch_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
) -> None:
    item = make_analysis(reviews[0], text="A shortened or rewritten review.")
    with pytest.raises(analysis.AnalysisError) as excinfo:
        run_with_payload(monkeypatch, reviews[:1], {"reviews": [item]})
    assert excinfo.value.code == "VALIDATION_ERROR"
    assert "does not exactly match" in excinfo.value.message


def test_unknown_review_id_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
) -> None:
    item = make_analysis(reviews[0], review_id="R999")
    with pytest.raises(analysis.AnalysisError) as excinfo:
        run_with_payload(monkeypatch, reviews[:1], {"reviews": [item]})
    assert excinfo.value.code == "VALIDATION_ERROR"
    assert "does not match any input review" in excinfo.value.message


def test_missing_review_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
) -> None:
    with pytest.raises(analysis.AnalysisError) as excinfo:
        run_with_payload(monkeypatch, reviews, {"reviews": [make_analysis(reviews[0])]})
    assert excinfo.value.code == "VALIDATION_ERROR"
    assert "Expected 2" in excinfo.value.message


def test_duplicate_review_in_response_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
) -> None:
    first = make_analysis(reviews[0])
    with pytest.raises(analysis.AnalysisError) as excinfo:
        run_with_payload(monkeypatch, reviews, {"reviews": [first, first]})
    assert excinfo.value.code == "VALIDATION_ERROR"
    assert "Duplicate analysis" in excinfo.value.message


def test_missing_or_extra_fields_are_rejected(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
) -> None:
    missing = make_analysis(reviews[0])
    del missing["themes"]
    with pytest.raises(analysis.AnalysisError) as excinfo:
        run_with_payload(monkeypatch, reviews[:1], {"reviews": [missing]})
    assert excinfo.value.code == "VALIDATION_ERROR"
    assert "missing keys" in excinfo.value.message

    extra = make_analysis(reviews[0], confidence=0.99)
    with pytest.raises(analysis.AnalysisError) as excinfo:
        run_with_payload(monkeypatch, reviews[:1], {"reviews": [extra]})
    assert excinfo.value.code == "VALIDATION_ERROR"
    assert "unexpected keys" in excinfo.value.message


@pytest.mark.parametrize(
    "payload",
    [
        [make_analysis({"review_id": "R1", "text": "Fast delivery and lovely packaging."})],
        {"reviews": [], "summary": {}},
        {"reviews": {"R1": "not a list"}},
        {"results": []},
        "not an object",
    ],
)
def test_top_level_structure_is_strict(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
    payload: Any,
) -> None:
    with pytest.raises(analysis.AnalysisError) as excinfo:
        run_with_payload(monkeypatch, reviews[:1], payload)
    assert excinfo.value.code == "VALIDATION_ERROR"


# ---------------------------------------------------------------------------
# API failures and missing key
# ---------------------------------------------------------------------------


def test_missing_api_key_fails_clearly_without_network(
    monkeypatch: pytest.MonkeyPatch,
    reviews: list[dict[str, str]],
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(analysis, "load_dotenv", lambda *args, **kwargs: False)
    fake = install_post(monkeypatch, exc=AssertionError("network must not be called"))

    with pytest.raises(analysis.AnalysisError) as excinfo:
        analysis.analyze_reviews(reviews)

    assert excinfo.value.code == "MISSING_API_KEY"
    assert "GEMINI_API_KEY" in excinfo.value.message
    assert ".env" in excinfo.value.message
    assert fake.calls == []


def test_placeholder_api_key_is_treated_as_missing(
    monkeypatch: pytest.MonkeyPatch,
    reviews: list[dict[str, str]],
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "replace-with-your-gemini-api-key")
    monkeypatch.setattr(analysis, "load_dotenv", lambda *args, **kwargs: False)
    install_post(monkeypatch, exc=AssertionError("network must not be called"))
    with pytest.raises(analysis.AnalysisError) as excinfo:
        analysis.analyze_reviews(reviews)
    assert excinfo.value.code == "MISSING_API_KEY"


def test_http_error_is_reported_and_key_is_redacted(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
) -> None:
    install_post(
        monkeypatch,
        FakeResponse(
            {"error": {"message": f"API key {TEST_KEY} not valid", "status": "INVALID_ARGUMENT"}},
            status_code=400,
        ),
    )
    with pytest.raises(analysis.AnalysisError) as excinfo:
        analysis.analyze_reviews(reviews)
    assert excinfo.value.code == "API_ERROR"
    assert "HTTP 400" in excinfo.value.message
    assert TEST_KEY not in excinfo.value.message
    assert "[REDACTED]" in excinfo.value.message


@pytest.mark.parametrize(
    ("raised", "expected_code"),
    [
        (requests.Timeout("timed out"), "API_TIMEOUT"),
        (requests.ConnectionError("network down"), "API_ERROR"),
    ],
)
def test_transport_failures_are_reported(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
    raised: Exception,
    expected_code: str,
) -> None:
    install_post(monkeypatch, exc=raised)
    with pytest.raises(analysis.AnalysisError) as excinfo:
        analysis.analyze_reviews(reviews)
    assert excinfo.value.code == expected_code


@pytest.mark.parametrize(
    "http_payload",
    [
        {"promptFeedback": {"blockReason": "SAFETY"}},
        {"candidates": []},
        {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": []}}]},
        {"candidates": [{"content": {"parts": [{"text": 123}]}}]},
        {"unexpected": "shape"},
    ],
)
def test_unusable_gemini_payloads_are_rejected(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
    http_payload: dict[str, Any],
) -> None:
    install_post(monkeypatch, FakeResponse(http_payload))
    with pytest.raises(analysis.AnalysisError) as excinfo:
        analysis.analyze_reviews(reviews)
    assert excinfo.value.code == "API_RESPONSE"


def test_non_json_http_response_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
) -> None:
    install_post(monkeypatch, FakeResponse(json_error=True))
    with pytest.raises(analysis.AnalysisError) as excinfo:
        analysis.analyze_reviews(reviews)
    assert excinfo.value.code == "API_RESPONSE"


def test_thought_parts_are_ignored_when_extracting_text(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    reviews: list[dict[str, str]],
) -> None:
    raw = json_payload([make_analysis(reviews[0])])
    payload = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"text": "internal reasoning that is not JSON", "thought": True},
                        {"text": raw},
                    ]
                }
            }
        ]
    }
    install_post(monkeypatch, FakeResponse(payload))
    result = analysis.analyze_reviews(reviews[:1])
    assert result[0]["review_id"] == reviews[0]["review_id"]


# ---------------------------------------------------------------------------
# CLI (offline, mocked Gemini)
# ---------------------------------------------------------------------------


def test_cli_on_sample_csv_prints_validated_json(
    monkeypatch: pytest.MonkeyPatch,
    gemini_env: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    sample = analysis.load_reviews(CSV_PATH)
    sentiments = ["positive", "neutral", "negative"]
    scores = [0.8, 0.0, -0.7]
    urgencies = ["low", "medium", "high"]
    mocked = [
        make_analysis(
            review,
            sentiment=sentiments[index % 3],
            score=scores[index % 3],
            themes=["customer experience"],
            urgency=urgencies[index % 3],
        )
        for index, review in enumerate(sample)
    ]
    fake = install_post(
        monkeypatch,
        FakeResponse(gemini_http_response(json_payload(mocked))),
    )

    exit_code = analysis.main([str(CSV_PATH)])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    output = json.loads(captured.out)
    assert set(output.keys()) == {"summary", "reviews"}
    assert len(output["reviews"]) == 20
    assert [item["review_id"] for item in output["reviews"]] == [row["review_id"] for row in sample]
    assert output["summary"] == {"positive": 7, "neutral": 7, "negative": 6, "avg_score": 0.07}
    assert len(fake.calls) == 1
    assert TEST_KEY not in captured.out
    assert TEST_KEY not in captured.err


def test_cli_missing_key_returns_error_without_traceback(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(analysis, "load_dotenv", lambda *args, **kwargs: False)
    install_post(monkeypatch, exc=AssertionError("network must not be called"))

    exit_code = analysis.main([str(CSV_PATH)])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert captured.out == ""
    assert "Error [MISSING_API_KEY]" in captured.err
    assert "GEMINI_API_KEY" in captured.err
    assert "Traceback" not in captured.err


def test_cli_reports_missing_csv_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = analysis.main([str(tmp_path / "nope.csv")])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "Error [INVALID_INPUT]" in captured.err
