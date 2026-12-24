"""CORA web application entry point.

Step 2 provides the Flask shell, the page route and a health check. Upload,
analysis and results routes are added in step 4.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template

import db

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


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

    app.config["MAX_CONTENT_LENGTH"] = int(app.config["MAX_UPLOAD_MB"]) * 1024 * 1024
    app.json.sort_keys = False
    db.init_db(app.config["DATABASE"])

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/health")
    def health():
        return jsonify({"ok": True, "data": {"status": "ok", "service": "CORA"}})

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(
        host="127.0.0.1",
        port=int(os.getenv("PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
    )
