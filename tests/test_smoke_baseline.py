"""Smoke tests for app startup and Stockfish engine availability."""

import pytest

from app import create_app
from app.services.engine_service import EngineUnavailableError, engine_service


def test_app_loads():
    app = create_app("testing")
    assert app is not None
    assert app.config["TESTING"] is True


def test_stockfish_starts_and_reports_name():
    app = create_app("testing")
    with app.app_context():
        try:
            engine = engine_service._ensure_started()
            name = engine.id.get("name", "")
            assert "Stockfish" in name, f"Unexpected engine name: {name!r}"
        except EngineUnavailableError as exc:
            pytest.fail(f"Stockfish failed to start: {exc}")
        finally:
            engine_service.shutdown()
