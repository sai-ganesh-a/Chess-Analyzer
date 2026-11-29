"""
Application configuration.

Configuration values are read from environment variables (via a .env file
in development) so that secrets and machine-specific paths never need to be
hard-coded into the source tree.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

# Load a .env file if present (development convenience only).
load_dotenv(BASE_DIR / ".env")


def _find_stockfish_binary() -> str:
    """Best-effort auto-detection of the Stockfish binary if not configured."""
    candidates = [
        os.environ.get("STOCKFISH_PATH", ""),
        "/usr/games/stockfish",
        "/usr/bin/stockfish",
        "/usr/local/bin/stockfish",
        "/opt/homebrew/bin/stockfish",
        "stockfish",
        "stockfish.exe",
    ]
    for candidate in candidates:
        if candidate and (Path(candidate).is_file() or candidate in ("stockfish", "stockfish.exe")):
            return candidate
    return "stockfish"


class Config:
    """Base configuration shared by all environments."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-please-change")

    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{BASE_DIR / 'chess.db'}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # Sessions / cookies
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_DURATION = 60 * 60 * 24 * 14  # 14 days

    # CSRF (Flask-WTF)
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None

    # Rate limiting
    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_DEFAULT = "200 per hour"

    # Stockfish engine settings
    STOCKFISH_PATH = _find_stockfish_binary()
    STOCKFISH_DEPTH = int(os.environ.get("STOCKFISH_DEPTH", 16))
    STOCKFISH_THREADS = int(os.environ.get("STOCKFISH_THREADS", 1))
    STOCKFISH_HASH_MB = int(os.environ.get("STOCKFISH_HASH_MB", 128))
    STOCKFISH_MULTIPV = int(os.environ.get("STOCKFISH_MULTIPV", 3))
    STOCKFISH_MOVETIME_MS = int(os.environ.get("STOCKFISH_MOVETIME_MS", 800))

    # Standardized Game Review settings (single source of truth)
    ANALYSIS_DEPTH = int(os.environ.get("ANALYSIS_DEPTH", STOCKFISH_DEPTH))
    ANALYSIS_MULTIPV = int(os.environ.get("ANALYSIS_MULTIPV", STOCKFISH_MULTIPV))
    ANALYSIS_TIMEOUT_MS = int(os.environ.get("ANALYSIS_TIMEOUT_MS", 30000))
    ANALYSIS_DEBUG = os.environ.get("ANALYSIS_DEBUG", "").lower() in ("1", "true", "yes")
    BOOK_MAX_PLY = int(os.environ.get("BOOK_MAX_PLY", 30))

    # AI coaching (optional -- feature is disabled gracefully if unset)
    # Uses Google's Gemini API, which has a free tier via Google AI Studio:
    # https://aistudio.google.com/apikey
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
    AI_MODEL = os.environ.get("AI_MODEL", "gemini-2.0-flash")

    # Logging
    LOG_DIR = BASE_DIR / "logs"


class DevelopmentConfig(Config):
    DEBUG = True
    SQLALCHEMY_ECHO = False


class TestingConfig(Config):
    TESTING = True
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
    STOCKFISH_MOVETIME_MS = 100
    STOCKFISH_DEPTH = 8
    STOCKFISH_THREADS = 1
    ANALYSIS_DEPTH = 8
    ANALYSIS_MULTIPV = 3
    ANALYSIS_TIMEOUT_MS = 10000


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
