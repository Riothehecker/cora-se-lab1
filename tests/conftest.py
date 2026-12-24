"""Shared pytest setup: make the project importable and provide temp-DB apps."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import app as app_module  # noqa: E402


@pytest.fixture
def make_app(tmp_path):
    """Build a Flask app backed by a temporary SQLite DB (never data/cora.db)."""

    def _make(**overrides):
        config = {"TESTING": True, "DATABASE": str(tmp_path / "cora-test.db")}
        config.update(overrides)
        return app_module.create_app(config)

    return _make


@pytest.fixture
def flask_app(make_app):
    return make_app()


@pytest.fixture
def client(flask_app):
    return flask_app.test_client()


@pytest.fixture
def db_path(flask_app):
    return flask_app.config["DATABASE"]
