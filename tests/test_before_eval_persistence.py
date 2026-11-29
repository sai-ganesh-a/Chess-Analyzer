"""Tests for Step 2: eval_cp_before / eval_mate_before persistence and usage."""

from __future__ import annotations

import chess

from app.extensions import db
from app.models import Game, Move, User
from app.services.accuracy_service import calculate_game_accuracies, calculate_move_accuracy
from app.services.analysis_service import analyze_game_sequential
from app.services.blunder_explanation_service import explain_blunder
from app.services.engine_service import engine_service
from app.services.pgn_service import parse_pgn


def test_fools_mate_ply3_blunder_explanation_has_large_cp_loss(app):
    """Fool's Mate ply 3 (g4) must show a large centipawn loss in explain_blunder, not 0."""
    with app.app_context():
        try:
            parsed = parse_pgn("1. f3 e5 2. g4 Qh4# 0-1")
            analyzed = analyze_game_sequential(parsed["moves"], depth=10)
            ply3 = analyzed[2]
            assert ply3["move_san"] == "g4"
            assert ply3["eval_cp_before"] is not None

            explanation = explain_blunder(
                fen_before=ply3["fen_before"],
                played_san=ply3["move_san"],
                played_uci=ply3["move_uci"],
                ply_number=ply3["ply_number"],
                classification=ply3["classification"],
                eval_cp_before=ply3["eval_cp_before"],
                eval_mate_before=ply3["eval_mate_before"],
                eval_cp_after=ply3["eval_cp_after"],
                eval_mate_after=ply3["eval_mate_after"],
                best_move_uci=ply3["best_move_uci"],
                best_move_san=ply3["best_move_san"],
                depth=10,
            )
            assert explanation["centipawn_loss"] > 2000
        finally:
            engine_service.shutdown()


def test_ply1_null_before_eval_uses_real_startpos_eval(app):
    """When ply 1 has NULL before-eval, calculate_game_accuracies evaluates startpos once."""
    with app.app_context():
        try:
            start_lines = engine_service.analyze_fen(chess.STARTING_FEN, multipv=1)
            real_start_cp = start_lines[0].eval_cp
            assert real_start_cp is not None and real_start_cp > 10

            # Play a weak ply-1 move (e.g. -65 cp after 1. f3)
            moves = [
                {
                    "ply_number": 1,
                    "fen_before": chess.STARTING_FEN,
                    "eval_cp": -65,
                    "eval_mate": None,
                    "eval_cp_before": None,
                    "eval_mate_before": None,
                    "classification": "Inaccuracy",
                }
            ]
            res = calculate_game_accuracies(moves)
            expected_acc = calculate_move_accuracy(real_start_cp, None, -65, None, "Inaccuracy")
            assert res["white"]["accuracy"] == expected_acc
            assert res["white"]["acpl"] == max(0, real_start_cp - (-65))
        finally:
            engine_service.shutdown()


def test_old_game_with_null_before_eval_loads_and_reports_safely(app, client):
    """Existing saved games with NULL eval_cp_before / eval_mate_before load without error."""
    user = User(username="legacy_user", email="legacy@example.com")
    user.set_password("SecretPass123")
    db.session.add(user)
    db.session.flush()

    game = Game(user_id=user.id, title="Legacy Game", white="Alice", black="Bob")
    db.session.add(game)
    db.session.flush()

    db.session.add(
        Move(
            game_id=game.id,
            ply_number=1,
            move_san="e4",
            move_uci="e2e4",
            fen_before=chess.STARTING_FEN,
            fen_after="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
            eval_cp_before=None,
            eval_mate_before=None,
            eval_cp=30,
            eval_mate=None,
            best_move_uci="e2e4",
            classification="Best",
        )
    )
    db.session.commit()

    client.post("/auth/login", data={"username": "legacy_user", "password": "SecretPass123"})

    try:
        resp_game = client.get(f"/api/game/{game.id}")
        assert resp_game.status_code == 200
        game_data = resp_game.get_json()["data"]
        assert game_data["moves"][0]["eval_cp_before"] is None
        assert game_data["moves"][0]["eval_mate_before"] is None

        resp_report = client.get(f"/api/game/{game.id}/performance_report")
        assert resp_report.status_code == 200
        report_data = resp_report.get_json()["data"]
        assert report_data["performance"]["white"]["accuracy"] == 100.0
    finally:
        engine_service.shutdown()
