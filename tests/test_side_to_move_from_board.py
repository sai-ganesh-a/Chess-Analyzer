"""Tests for Step 3: side-to-move derived from fen_before rather than ply parity."""

from __future__ import annotations

import chess

from app.services.accuracy_service import (
    calculate_game_accuracies,
    normalize_eval_for_ply,
)
from app.services.analysis_service import analyze_game_sequential
from app.services.engine_service import engine_service
from app.services.pgn_service import parse_pgn
from app.utils.chess_utils import is_white_move_from_move, ply_and_move_number_from_fen


def test_standard_start_color_eval_and_accuracy(app):
    """Standard start: ply 1 is White, ply 2 is Black; non-book moves are counted for both sides."""
    with app.app_context():
        try:
            # 1. e4 e5 are Book Move (excluded); 2. h3 d5 3. exd5 Qxd5 are all non-book
            parsed = parse_pgn("1. e4 e5 2. h3 d5 3. exd5 Qxd5 *")
            assert parsed["moves"][0]["ply_number"] == 1
            assert parsed["moves"][0]["side"] == "white"
            assert parsed["moves"][1]["ply_number"] == 2
            assert parsed["moves"][1]["side"] == "black"

            res = analyze_game_sequential(parsed["moves"], depth=10)
            assert res[0]["side"] == "white"
            assert res[1]["side"] == "black"

            acc = calculate_game_accuracies([
                {
                    "ply_number": r["ply_number"],
                    "fen_before": r["fen_before"],
                    "eval_cp_before": r["eval_cp_before"],
                    "eval_mate_before": r["eval_mate_before"],
                    "eval_cp": r["eval_cp_after"],
                    "eval_mate": r["eval_mate_after"],
                    "classification": r["classification"],
                }
                for r in res
            ])
            assert acc["white"]["moves_analyzed"] == 2
            assert acc["black"]["moves_analyzed"] == 2
        finally:
            engine_service.shutdown()


def test_custom_fen_black_to_move_attribution_and_eval_sign(app):
    """Custom FEN with Black to move attributes moves & evals to Black, even if ply=1."""
    black_fen = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 2 3"
    ply, move_num, is_white = ply_and_move_number_from_fen(black_fen)
    assert ply == 6
    assert move_num == 3
    assert is_white is False

    # Even if a legacy caller passed ply_number=1 (odd), fen_before determines Black
    synthetic_move = {
        "ply_number": 1,
        "fen_before": black_fen,
        "eval_cp_before": -50,   # White POV: -50 (Black +50)
        "eval_cp": 200,          # White POV: +200 (Black -200, a 250 cp blunder by Black)
        "classification": "Blunder",
    }
    assert is_white_move_from_move(synthetic_move) is False

    norm_b, _ = normalize_eval_for_ply(-50, None, is_white_move_from_move(synthetic_move))
    norm_a, _ = normalize_eval_for_ply(200, None, is_white_move_from_move(synthetic_move))
    assert norm_b == 50
    assert norm_a == -200

    acc = calculate_game_accuracies([synthetic_move])
    assert acc["white"]["moves_analyzed"] == 0
    assert acc["black"]["moves_analyzed"] == 1
    assert acc["black"]["acpl"] == 250.0
    assert acc["black"]["accuracy"] < 50.0


def test_custom_fen_white_to_move_at_move_25(app):
    """Custom FEN with White to move at move 25 starts at ply 49 and attributes to White."""
    fen_25 = "8/8/4k3/8/8/4K3/4P3/8 w - - 0 25"
    ply, move_num, is_white = ply_and_move_number_from_fen(fen_25)
    assert ply == 49
    assert move_num == 25
    assert is_white is True

    board = chess.Board(fen_25)
    move = board.parse_san("Kd3")
    fen_after = board.copy()
    fen_after.push(move)

    with app.app_context():
        try:
            res = analyze_game_sequential(
                [{"fen_before": fen_25, "move_uci": move.uci()}],
                depth=10,
            )
            assert len(res) == 1
            assert res[0]["ply_number"] == 49
            assert res[0]["side"] == "white"

            acc = calculate_game_accuracies([
                {
                    "ply_number": res[0]["ply_number"],
                    "side": res[0]["side"],
                    "fen_before": res[0]["fen_before"],
                    "eval_cp_before": res[0]["eval_cp_before"],
                    "eval_mate_before": res[0]["eval_mate_before"],
                    "eval_cp": res[0]["eval_cp_after"],
                    "eval_mate": res[0]["eval_mate_after"],
                    "classification": res[0]["classification"],
                }
            ])
            assert acc["white"]["moves_analyzed"] == 1
            assert acc["black"]["moves_analyzed"] == 0
        finally:
            engine_service.shutdown()
