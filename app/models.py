"""
SQLAlchemy ORM models for the Chess Analysis application.

Tables
------
User        - registered accounts
Game        - an imported/played game (PGN header info)
Move        - individual half-moves belonging to a Game, in order
Position    - a FEN position that has been analyzed at least once (cache)
Analysis    - a stored Stockfish analysis result linked to a Position
Favorite    - a user's bookmarked position or game
Setting     - per-user application preferences (theme, board theme, etc.)
"""

from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    chess_com_username = db.Column(db.String(80), nullable=True, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    last_login_at = db.Column(db.DateTime, nullable=True)
    last_synced_at = db.Column(db.DateTime, nullable=True)
    is_active_account = db.Column(db.Boolean, default=True, nullable=False)

    games = db.relationship("Game", back_populates="owner", cascade="all, delete-orphan", lazy="dynamic")
    favorites = db.relationship("Favorite", back_populates="user", cascade="all, delete-orphan", lazy="dynamic")
    settings = db.relationship("Setting", back_populates="user", uselist=False, cascade="all, delete-orphan")

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    # Flask-Login expects get_id() to return a string; UserMixin already provides
    # this using self.id, so no override is required.

    def __repr__(self):
        return f"<User {self.username}>"


class Game(db.Model):
    __tablename__ = "games"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    # PGN seven-tag roster
    event = db.Column(db.String(255), default="Casual Analysis")
    site = db.Column(db.String(255), default="Chess Analysis App")
    game_date = db.Column(db.String(20), default="????.??.??")
    round_ = db.Column(db.String(20), default="-")
    white = db.Column(db.String(120), default="White")
    black = db.Column(db.String(120), default="Black")
    result = db.Column(db.String(10), default="*")

    eco_code = db.Column(db.String(10), nullable=True, index=True)
    opening_name = db.Column(db.String(255), nullable=True)
    opening_variation = db.Column(db.String(255), nullable=True)

    # Which side the account owner played, when known (e.g. reliably known for
    # Chess.com imports via perspective_side). Left null when ambiguous (e.g. a
    # manually-analyzed third-party game) so AI pattern analysis can skip it
    # rather than guess.
    owner_side = db.Column(db.String(10), nullable=True)

    time_control = db.Column(db.String(50), nullable=True)
    game_url = db.Column(db.String(500), nullable=True, index=True)

    initial_fen = db.Column(db.String(100), default="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
    pgn_raw = db.Column(db.Text, nullable=True)

    title = db.Column(db.String(255), default="Untitled Game")
    notes = db.Column(db.Text, nullable=True)

    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    owner = db.relationship("User", back_populates="games")
    moves = db.relationship(
        "Move", back_populates="game", cascade="all, delete-orphan",
        order_by="Move.ply_number", lazy="dynamic",
    )
    favorites = db.relationship("Favorite", back_populates="game", cascade="all, delete-orphan")

    __table_args__ = (
        db.Index("ix_games_user_created", "user_id", "created_at"),
    )

    def __repr__(self):
        return f"<Game {self.id} {self.white} vs {self.black}>"


class Move(db.Model):
    __tablename__ = "moves"

    id = db.Column(db.Integer, primary_key=True)
    game_id = db.Column(db.Integer, db.ForeignKey("games.id", ondelete="CASCADE"), nullable=False, index=True)

    ply_number = db.Column(db.Integer, nullable=False)  # 1 = White's 1st move, 2 = Black's 1st move, ...
    move_san = db.Column(db.String(20), nullable=False)
    move_uci = db.Column(db.String(10), nullable=False)
    fen_before = db.Column(db.String(100), nullable=False)
    fen_after = db.Column(db.String(100), nullable=False, index=True)

    eval_cp_before = db.Column(db.Integer, nullable=True)  # centipawn score before this move (from White's POV)
    eval_mate_before = db.Column(db.Integer, nullable=True)  # mate-in-N before this move, if forced mate
    eval_cp = db.Column(db.Integer, nullable=True)       # centipawn score after this move (from White's POV)
    eval_mate = db.Column(db.Integer, nullable=True)      # mate-in-N after this move, if forced mate
    best_move_uci = db.Column(db.String(10), nullable=True)
    classification = db.Column(db.String(20), nullable=True, index=True)  # Best / Blunder / etc.
    ai_commentary = db.Column(db.Text, nullable=True)     # Cached AI coaching explanation JSON / text

    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    game = db.relationship("Game", back_populates="moves")

    __table_args__ = (
        db.UniqueConstraint("game_id", "ply_number", name="uq_move_game_ply"),
        db.Index("ix_moves_game_ply", "game_id", "ply_number"),
    )

    def __repr__(self):
        return f"<Move {self.ply_number}:{self.move_san}>"


class Position(db.Model):
    """A cache of analyzed FEN positions so repeated analysis is instant."""

    __tablename__ = "positions"

    id = db.Column(db.Integer, primary_key=True)
    fen = db.Column(db.String(120), unique=True, nullable=False, index=True)
    opening_name = db.Column(db.String(255), nullable=True)
    opening_variation = db.Column(db.String(255), nullable=True)
    eco_code = db.Column(db.String(10), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    analyses = db.relationship("Analysis", back_populates="position", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Position {self.fen[:30]}...>"


class Analysis(db.Model):
    """A single Stockfish analysis result (one engine line / depth) for a Position."""

    __tablename__ = "analyses"

    id = db.Column(db.Integer, primary_key=True)
    position_id = db.Column(db.Integer, db.ForeignKey("positions.id", ondelete="CASCADE"), nullable=False, index=True)

    depth = db.Column(db.Integer, nullable=False)
    multipv_rank = db.Column(db.Integer, default=1, nullable=False)  # 1 = principal line
    eval_cp = db.Column(db.Integer, nullable=True)
    eval_mate = db.Column(db.Integer, nullable=True)
    best_move_uci = db.Column(db.String(10), nullable=True)
    pv_line = db.Column(db.Text, nullable=True)  # space-separated UCI moves
    nodes = db.Column(db.Integer, nullable=True)
    nps = db.Column(db.Integer, nullable=True)
    thinking_time_ms = db.Column(db.Integer, nullable=True)
    engine_name = db.Column(db.String(80), default="Stockfish")
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    position = db.relationship("Position", back_populates="analyses")

    __table_args__ = (
        db.Index("ix_analysis_position_depth", "position_id", "depth"),
    )

    def __repr__(self):
        return f"<Analysis pos={self.position_id} depth={self.depth} cp={self.eval_cp}>"


class Favorite(db.Model):
    __tablename__ = "favorites"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    game_id = db.Column(db.Integer, db.ForeignKey("games.id", ondelete="CASCADE"), nullable=True, index=True)

    fen = db.Column(db.String(120), nullable=True)
    label = db.Column(db.String(255), default="Untitled Position")
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="favorites")
    game = db.relationship("Game", back_populates="favorites")

    __table_args__ = (
        db.Index("ix_favorites_user_created", "user_id", "created_at"),
    )


class Setting(db.Model):
    __tablename__ = "settings"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)

    theme = db.Column(db.String(20), default="dark")               # dark | light
    board_theme = db.Column(db.String(30), default="walnut")
    piece_theme = db.Column(db.String(30), default="classic")
    show_coordinates = db.Column(db.Boolean, default=True)
    show_legal_moves = db.Column(db.Boolean, default=True)
    auto_analyze = db.Column(db.Boolean, default=True)
    engine_depth = db.Column(db.Integer, default=16)
    engine_multipv = db.Column(db.Integer, default=3)

    user = db.relationship("User", back_populates="settings")
