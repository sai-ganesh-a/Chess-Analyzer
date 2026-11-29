"""
Application factory for the Chess Analysis Flask application.
"""

import logging
import os
from logging.handlers import RotatingFileHandler

from flask import Flask, render_template

from config import config_by_name
from app.extensions import csrf, db, limiter, login_manager, migrate


def create_app(config_name: str | None = None) -> Flask:
    """Construct and configure the Flask application."""
    config_name = config_name or os.environ.get("FLASK_CONFIG", "development")
    app = Flask(__name__, instance_relative_config=False)
    app.config.from_object(config_by_name[config_name])

    _init_extensions(app)
    _init_logging(app)
    _init_engine(app)
    _register_blueprints(app)
    _register_error_handlers(app)
    _register_shell_context(app)
    _register_engine_teardown(app)

    return app


def _init_extensions(app: Flask) -> None:
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    from app.models import User

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    @login_manager.unauthorized_handler
    def unauthorized():
        from flask import flash, redirect, request, url_for
        if request.path.startswith("/api/") or request.is_json:
            from app.utils.helpers import json_error
            return json_error("Authentication required to access this endpoint.", status_code=401)
        flash("Please log in to access this page.", "info")
        return redirect(url_for("auth.login"))


def _init_logging(app: Flask) -> None:
    log_dir = app.config.get("LOG_DIR", "logs")
    os.makedirs(log_dir, exist_ok=True)

    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s [%(name)s] %(message)s"
    )

    if not any(isinstance(h, RotatingFileHandler) for h in app.logger.handlers):
        try:
            app_handler = RotatingFileHandler(os.path.join(log_dir, "app.log"), maxBytes=1_000_000, backupCount=3, delay=True)
            app_handler.setFormatter(formatter)
            app_handler.setLevel(logging.INFO)
            app.logger.addHandler(app_handler)
            app.logger.setLevel(logging.INFO)
        except Exception:
            pass

    engine_logger = logging.getLogger("chess_engine")
    if not any(isinstance(h, RotatingFileHandler) for h in engine_logger.handlers):
        try:
            engine_handler = RotatingFileHandler(os.path.join(log_dir, "engine.log"), maxBytes=1_000_000, backupCount=3, delay=True)
            engine_handler.setFormatter(formatter)
            engine_handler.setLevel(logging.INFO)
            engine_logger.addHandler(engine_handler)
            engine_logger.setLevel(logging.INFO)
        except Exception:
            pass

    request_logger = logging.getLogger("request_logger")
    if not any(isinstance(h, RotatingFileHandler) for h in request_logger.handlers):
        try:
            request_handler = RotatingFileHandler(os.path.join(log_dir, "requests.log"), maxBytes=1_000_000, backupCount=3, delay=True)
            request_handler.setFormatter(formatter)
            request_handler.setLevel(logging.INFO)
            request_logger.addHandler(request_handler)
            request_logger.setLevel(logging.INFO)
        except Exception:
            pass

    @app.after_request
    def log_request(response):
        from flask import request
        try:
            request_logger.info(
                "%s %s -> %s", request.method, request.full_path.rstrip("?"), response.status_code
            )
        except Exception:
            pass
        return response


def _init_engine(app: Flask) -> None:
    from app.services.engine_service import engine_service
    engine_service.init_app(app)

    from app.services import ai_commentary_service
    ai_commentary_service.init_app(app)


def _register_blueprints(app: Flask) -> None:
    from app.auth import auth_bp
    from app.main import main_bp
    from app.api import api_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(api_bp, url_prefix="/api")


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(403)
    def forbidden(_error):
        from flask import request
        if request.path.startswith("/api/") or request.is_json:
            from app.utils.helpers import json_error
            return json_error("Access forbidden.", status_code=403)
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        from flask import request
        if request.path.startswith("/api/") or request.is_json:
            from app.utils.helpers import json_error
            return json_error("Resource not found.", status_code=404)
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(error):
        app.logger.error("Internal server error: %s", error)
        db.session.rollback()
        from flask import request
        if request.path.startswith("/api/") or request.is_json:
            from app.utils.helpers import json_error
            return json_error("Internal server error occurred.", status_code=500)
        return render_template("errors/500.html"), 500


def _register_shell_context(app: Flask) -> None:
    @app.shell_context_processor
    def make_shell_context():
        from app.models import Analysis, Favorite, Game, Move, Position, Setting, User
        return {
            "db": db, "User": User, "Game": Game, "Move": Move,
            "Position": Position, "Analysis": Analysis, "Favorite": Favorite,
            "Setting": Setting,
        }


def _register_engine_teardown(app: Flask) -> None:
    """Ensure the persistent Stockfish process is cleanly shut down on exit."""
    import atexit
    from app.services.engine_service import engine_service

    atexit.register(engine_service.shutdown)
