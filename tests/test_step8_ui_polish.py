"""Tests for Step 8 UI polish & Check 2 ACPL_MAX_MOVE_LOSS config."""

from __future__ import annotations

import chess

from app import db
from app.config import classification_config as cls_cfg
from app.models import Game, Move
from app.services import accuracy_service


def test_acpl_max_move_loss_in_classification_config():
    """ACPL_MAX_MOVE_LOSS lives in classification_config and powers accuracy_service."""
    assert cls_cfg.ACPL_MAX_MOVE_LOSS == 1000
    assert accuracy_service.MAX_CPL_PER_MOVE == cls_cfg.ACPL_MAX_MOVE_LOSS


def test_get_game_computes_best_move_san_and_handles_invalid_fen_safely(client, app):
    """GET /api/game/<id> computes best_move_san from fen_before without crashing on bad/missing old rows."""
    from app.models import User

    with app.app_context():
        user = User(username="step8user", email="step8@test.com")
        user.set_password("SecurePass123")
        db.session.add(user)
        db.session.flush()

        game = Game(
            user_id=user.id,
            white="Alice",
            black="Bob",
            owner_side="white",
            result="*",
        )
        db.session.add(game)
        db.session.flush()

        m1 = Move(
            game_id=game.id,
            ply_number=1,
            move_san="e4",
            move_uci="e2e4",
            fen_before=chess.STARTING_FEN,
            fen_after="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
            best_move_uci="g1f3",
            classification="Missed win",
        )
        # Old/malformed row with invalid FEN and None best_move_uci must not crash
        m2 = Move(
            game_id=game.id,
            ply_number=2,
            move_san="e5",
            move_uci="e7e5",
            fen_before="not-a-valid-fen",
            fen_after="rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
            best_move_uci="e7e5",
            classification="Book Move",
        )
        db.session.add_all([m1, m2])
        db.session.commit()
        game_id = game.id

    login_resp = client.post("/auth/login", data={"username": "step8user", "password": "SecurePass123"}, follow_redirects=True)
    assert login_resp.status_code == 200

    resp = client.get(f"/api/game/{game_id}")
    assert resp.status_code == 200
    moves = resp.get_json()["data"]["moves"]
    assert moves[0]["best_move_san"] == "Nf3"
    assert moves[0]["classification"] == "Miss"
    assert moves[1]["best_move_san"] is None
