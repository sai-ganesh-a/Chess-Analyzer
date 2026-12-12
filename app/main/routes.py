"""Primary page routes: landing page, dashboard, and the analysis board."""

import chess

from flask import redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.main import main_bp
from app.models import Favorite, Game, Setting


@main_bp.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    return render_template("index.html")


@main_bp.route("/dashboard")
@login_required
def dashboard():
    recent_games = (
        Game.query.filter_by(user_id=current_user.id)
        .order_by(Game.updated_at.desc())
        .limit(10)
        .all()
    )
    favorites = (
        Favorite.query.filter_by(user_id=current_user.id)
        .order_by(Favorite.created_at.desc())
        .limit(10)
        .all()
    )
    total_games = Game.query.filter_by(user_id=current_user.id).count()

    settings = current_user.settings
    if settings is None:
        settings = Setting(user_id=current_user.id)
        db.session.add(settings)
        db.session.commit()

    return render_template(
        "dashboard.html",
        recent_games=recent_games,
        favorites=favorites,
        total_games=total_games,
        settings=settings,
    )


@main_bp.route("/games")
@login_required
def games():
    """Dedicated Games management page for Chess.com imports and saved games."""
    settings = current_user.settings
    if settings is None:
        settings = Setting(user_id=current_user.id)
        db.session.add(settings)
        db.session.commit()

    return render_template("games.html", settings=settings)


@main_bp.route("/analysis")
@main_bp.route("/analysis/<int:game_id>")
def analysis(game_id: int | None = None):
    """
    The interactive analysis board. Can be opened blank (starting position),
    with a FEN passed via query string (?fen=...), or bound to a saved game.
    """
    game = None
    initial_fen = request.args.get("fen", chess.STARTING_FEN)

    if game_id is not None:
        game = Game.query.get_or_404(game_id)
        if game.user_id != (current_user.id if current_user.is_authenticated else None):
            # Games are viewable only by their owner in this implementation.
            from flask import abort
            abort(403)
        initial_fen = game.initial_fen

    settings = current_user.settings if current_user.is_authenticated else None

    return render_template(
        "analysis.html",
        game=game,
        initial_fen=initial_fen,
        settings=settings,
    )


@main_bp.route("/report/<int:game_id>")
@login_required
def performance_report(game_id: int):
    """
    Dedicated Game Performance Report page for an analyzed game.
    """
    game = Game.query.get_or_404(game_id)
    if game.user_id != current_user.id:
        from flask import abort
        abort(403)

    settings = current_user.settings
    return render_template(
        "report.html",
        game=game,
        settings=settings,
    )

