"""General-purpose helper functions used across the application."""

from __future__ import annotations

import functools
import logging

from flask import jsonify
from werkzeug.exceptions import HTTPException

logger = logging.getLogger(__name__)


def json_error(message: str, status_code: int = 400, **extra):
    """Return a consistent JSON error envelope for API endpoints."""
    payload = {"success": False, "error": message}
    payload.update(extra)
    response = jsonify(payload)
    response.status_code = status_code
    return response


def json_success(data=None, **extra):
    """Return a consistent JSON success envelope for API endpoints."""
    payload = {"success": True}
    if data is not None:
        payload["data"] = data
    payload.update(extra)
    return jsonify(payload)


def handle_api_errors(func):
    """
    Decorator for API view functions: catches expected exceptions and
    converts them into clean JSON error responses instead of raw 500 pages.
    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        from app.services.ai_commentary_service import AIUnavailableError
        from app.services.chesscom_service import ChessComError
        from app.services.engine_service import EngineUnavailableError

        try:
            return func(*args, **kwargs)
        except EngineUnavailableError as exc:
            logger.error("Engine unavailable: %s", exc)
            return json_error(str(exc), status_code=503)
        except ChessComError as exc:
            logger.warning("Chess.com API error: %s", exc)
            return json_error(str(exc), status_code=502)
        except AIUnavailableError as exc:
            logger.warning("AI coaching unavailable: %s", exc)
            return json_error(str(exc), status_code=503)
        except HTTPException as exc:
            return json_error(exc.description, status_code=exc.code or 500)
        except ValueError as exc:
            return json_error(str(exc), status_code=400)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unhandled error in API endpoint")
            return json_error("An unexpected server error occurred.", status_code=500)

    return wrapper
