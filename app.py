"""CORA Flask application: page, review intake, analysis and results JSON API.

Routes
------
``GET /``               Single-page dashboard shell (``templates/index.html``).
``GET /api/health``     JSON health check used by the dashboard.
``POST /api/reviews``   Multipart CSV upload (field ``file``) or raw JSON list.
``POST /api/analyze``   Analyse all pending reviews with ``analysis.py``.
``GET /api/results``    Summary plus every analysed review in the shared shape.

Every API error is ``{"error": "message"}`` with status 400 or 500 and never
includes the Gemini API key.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from flask import Flask, Request, jsonify, render_template, request
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

import analysis
import db

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

CSV_HEADER = ["review_id", "text"]
CSV_HEADER_TEXT = "review_id,text"
_ANALYZE_LOCK = threading.Lock()
_KEY_QUERY_RE = re.compile(r"(?i)([?&]key=)[^&\s]+")


class ValidationError(Exception):
    """Client input failed validation; the message is safe to return."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _safe_message(message: Any, limit: int = 500) -> str:
    """Collapse whitespace, redact any Gemini key, and bound the message length."""
    text = str(message)
    key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if key:
        text = text.replace(key, "[REDACTED]")
    text = _KEY_QUERY_RE.sub(r"\1[REDACTED]", text)
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[: limit - 3].rstrip() + "..."
    return text


def _short(value: Any, limit: int = 80) -> str:
    text = str(value)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _too_large_message(config: Mapping[str, Any]) -> str:
    return (
        "Upload is too large. The maximum request size is "
        f"{config.get('MAX_UPLOAD_MB', 1)} MB."
    )


def _validate_reviews(items: list[Any]) -> list[dict[str, str]]:
    """Validate review rows and return clean ``{review_id, text}`` dicts."""
    if not items:
        raise ValidationError("At least one review is required.")
    normalized: list[dict[str, str]] = []
    seen: set[str] = set()
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ValidationError(
                f"Review at position {index} must be an object with review_id and text."
            )
        review_id = item.get("review_id")
        text = item.get("text")
        if not isinstance(review_id, str) or not review_id.strip():
            raise ValidationError(
                f"Review at position {index} must have a non-empty string review_id."
            )
        if not isinstance(text, str) or not text.strip():
            raise ValidationError(
                f"Review at position {index} (review_id '{_short(review_id)}') "
                "must have a non-empty string text."
            )
        if review_id in seen:
            raise ValidationError(
                f"Duplicate review_id in upload: '{_short(review_id)}'."
            )
        seen.add(review_id)
        normalized.append({"review_id": review_id, "text": text})
    return normalized


def _parse_csv_bytes(raw: bytes) -> list[dict[str, str]]:
    """Parse a UTF-8 ``review_id,text`` CSV upload into validated review dicts."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValidationError("CSV upload must be UTF-8 encoded.") from None
    if not text.strip():
        raise ValidationError(
            f"CSV upload is empty. Expected a header row: {CSV_HEADER_TEXT}."
        )
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""))
        header = reader.fieldnames
        if header != CSV_HEADER:
            got = ",".join(header) if header else "an empty file"
            raise ValidationError(
                f"CSV upload must have exactly the header: {CSV_HEADER_TEXT} "
                f"(got {got})."
            )
        rows: list[dict[str, Any]] = []
        for line_number, row in enumerate(reader, start=2):
            if None in row or set(row.keys()) != set(CSV_HEADER):
                raise ValidationError(
                    f"CSV row {line_number} must contain exactly two columns: "
                    f"{CSV_HEADER_TEXT}."
                )
            rows.append(row)
    except csv.Error as exc:
        raise ValidationError(f"Could not parse CSV upload: {exc}") from None
    return _validate_reviews(rows)


def _parse_upload(req: Request, config: Mapping[str, Any]) -> list[dict[str, str]]:
    """Read either a multipart CSV file or a raw JSON list of reviews."""
    limit = config.get("MAX_CONTENT_LENGTH")
    limit_bytes = int(limit) if limit is not None else None
    length = req.content_length
    if limit_bytes is not None and length is not None and length > limit_bytes:
        raise ValidationError(_too_large_message(config))
    max_reviews = int(config["MAX_REVIEWS_PER_BATCH"])

    if req.mimetype == "multipart/form-data" or req.files:
        upload = req.files.get("file")
        if upload is None or not upload.filename:
            raise ValidationError(
                "Upload a CSV file in the multipart form field named 'file'."
            )
        if limit_bytes is not None:
            raw = upload.read(limit_bytes + 1)
            if len(raw) > limit_bytes:
                raise ValidationError(_too_large_message(config))
        else:
            raw = upload.read()
        reviews = _parse_csv_bytes(raw)
    else:
        raw = req.get_data()
        if limit_bytes is not None and len(raw) > limit_bytes:
            raise ValidationError(_too_large_message(config))
        if not raw or not raw.strip():
            raise ValidationError(
                "Request body is empty. Upload a CSV file in the multipart field "
                "'file' or send a JSON list of reviews."
            )
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ValidationError("Request body must be UTF-8 encoded JSON.") from None
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValidationError(
                "Request body must be a valid JSON list of reviews "
                f"(line {exc.lineno}, column {exc.colno}: {exc.msg})."
            ) from None
        if not isinstance(payload, list):
            raise ValidationError(
                "JSON body must be a list of reviews, each with review_id and text."
            )
        reviews = _validate_reviews(payload)

    if len(reviews) > max_reviews:
        raise ValidationError(
            f"Too many reviews: {len(reviews)}. The maximum is {max_reviews} per batch."
        )
    return reviews


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(
        DATABASE=str(BASE_DIR / os.getenv("DATABASE_PATH", "data/cora.db")),
        MAX_UPLOAD_MB=int(os.getenv("MAX_UPLOAD_MB", "1")),
        MAX_REVIEWS_PER_BATCH=int(os.getenv("MAX_REVIEWS_PER_BATCH", "200")),
        LLM_MODEL=os.getenv("LLM_MODEL", "gemini-2.5-flash"),
    )
    if test_config:
        app.config.update(test_config)
    if not (test_config and "MAX_CONTENT_LENGTH" in test_config):
        app.config["MAX_CONTENT_LENGTH"] = int(app.config["MAX_UPLOAD_MB"]) * 1024 * 1024
    # Uploaded files are bounded by MAX_CONTENT_LENGTH; do not apply Flask's
    # separate 500 kB non-file form-field cap to CSV parts.
    app.config["MAX_FORM_MEMORY_SIZE"] = None
    # Python's csv module caps one field at 128 kB by default; allow any field
    # that can fit within the configured upload limit.
    if app.config.get("MAX_CONTENT_LENGTH") is not None:
        csv.field_size_limit(
            max(csv.field_size_limit(), int(app.config["MAX_CONTENT_LENGTH"]))
        )
    app.json.sort_keys = False
    db.init_db(app.config["DATABASE"])

    def api_error(message: Any, status: int):
        text = _safe_message(message)
        if not text:
            text = "Internal server error." if status >= 500 else "Request failed."
        return jsonify({"error": text}), status

    def is_api_request() -> bool:
        return request.path == "/api" or request.path.startswith("/api/")

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc: HTTPException):
        if not is_api_request():
            return exc.get_response()
        code = exc.code if exc.code is not None else 500
        status = 500 if code >= 500 else 400
        if isinstance(exc, RequestEntityTooLarge):
            message = _too_large_message(app.config)
        elif code == 404:
            message = f"API endpoint not found: {request.path}"
        elif code == 405:
            message = f"Method {request.method} is not allowed for {request.path}."
        else:
            message = exc.description or exc.name or "Request failed."
        return api_error(message, status)

    @app.errorhandler(Exception)
    def handle_unexpected_exception(exc: Exception):
        if isinstance(exc, HTTPException):
            return handle_http_exception(exc)
        app.logger.error(
            "Unhandled error on %s %s: %s",
            request.method,
            request.path,
            type(exc).__name__,
        )
        if not is_api_request():
            return "Internal server error", 500
        return api_error("Internal server error.", 500)

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/health")
    def health():
        return jsonify({"ok": True, "data": {"status": "ok", "service": "CORA"}})

    @app.post("/api/reviews")
    def create_reviews():
        try:
            reviews = _parse_upload(request, app.config)
        except ValidationError as exc:
            return api_error(exc.message, 400)
        except HTTPException:
            raise
        except Exception as exc:
            app.logger.error(
                "Could not read /api/reviews request: %s", type(exc).__name__
            )
            return api_error("Could not read the uploaded reviews.", 500)

        try:
            count = db.insert_reviews(app.config["DATABASE"], reviews)
        except db.DuplicateReviewError as exc:
            return api_error(str(exc), 400)
        except Exception as exc:
            app.logger.error("Could not store reviews: %s", type(exc).__name__)
            return api_error("Could not save reviews to the database.", 500)
        return jsonify({"count": count}), 201

    @app.post("/api/analyze")
    def analyze_pending_reviews():
        try:
            with _ANALYZE_LOCK:
                try:
                    pending = db.get_pending_reviews(app.config["DATABASE"])
                except Exception as exc:
                    app.logger.error(
                        "Could not load pending reviews: %s", type(exc).__name__
                    )
                    return api_error(
                        "Could not load pending reviews from the database.", 500
                    )
                if not pending:
                    return jsonify({"processed": 0}), 200

                try:
                    results = analysis.analyze_reviews(pending)
                except analysis.AnalysisError as exc:
                    return api_error(exc.message or "Analysis failed.", 500)
                except Exception as exc:
                    detail = _safe_message(str(exc)) or type(exc).__name__
                    return api_error(f"Analysis failed: {detail}", 500)

                try:
                    rows = db.validate_analysis_results(results, pending)
                    processed = db.save_analysis_results(
                        app.config["DATABASE"], rows
                    )
                except db.ResultValidationError as exc:
                    return api_error(
                        f"Analysis returned invalid results: {exc}", 500
                    )
                except Exception as exc:
                    app.logger.error(
                        "Could not store analysis results: %s", type(exc).__name__
                    )
                    return api_error(
                        "Could not save analysis results to the database.", 500
                    )
                return jsonify({"processed": processed}), 200
        except Exception as exc:
            app.logger.error("Unexpected /api/analyze error: %s", type(exc).__name__)
            return api_error("Analysis request failed.", 500)

    @app.get("/api/results")
    def results():
        try:
            reviews = db.get_analyzed_results(app.config["DATABASE"])
            summary = analysis.summarize(reviews)
        except Exception as exc:
            app.logger.error("Could not load results: %s", type(exc).__name__)
            return api_error("Could not load results from the database.", 500)
        return jsonify({"summary": summary, "reviews": reviews}), 200

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(
        host="127.0.0.1",
        port=int(os.getenv("PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
    )
