"""Tests for Step 7: Lichess-style volatility-weighted + harmonic-mean accuracy aggregation."""

from __future__ import annotations

from app.services.accuracy_service import calculate_game_accuracies
from app.services.game_performance_service import generate_game_performance_report


def test_perfect_game_is_100():
    """A perfect game (all Best moves) scores 100.0 for both sides."""
    moves = [
        {"ply_number": 1, "side": "white", "eval_cp_before": 20, "eval_mate_before": None, "eval_cp": 20, "eval_mate": None, "classification": "Best"},
        {"ply_number": 2, "side": "black", "eval_cp_before": 20, "eval_mate_before": None, "eval_cp": 20, "eval_mate": None, "classification": "Best"},
        {"ply_number": 3, "side": "white", "eval_cp_before": 20, "eval_mate_before": None, "eval_cp": 25, "eval_mate": None, "classification": "Best"},
        {"ply_number": 4, "side": "black", "eval_cp_before": 25, "eval_mate_before": None, "eval_cp": 20, "eval_mate": None, "classification": "Best"},
    ]
    res = calculate_game_accuracies(moves)
    assert res["white"]["accuracy"] == 100.0
    assert res["black"]["accuracy"] == 100.0
    assert res["white"]["acpl"] == 0.0
    assert res["black"]["acpl"] == 0.0


def test_one_huge_blunder_lowers_score_more_than_several_small_inaccuracies():
    """One huge blunder (-400 cp) lowers accuracy more than 4x -100 cp inaccuracies (same 400 cp total loss)."""
    # Game A: White has 4x 100 cp losses (from 0 -> -100, then opponent restores 0, etc.)
    small_loss_moves = []
    for i in range(4):
        ply_w = 2 * i + 1
        ply_b = 2 * i + 2
        small_loss_moves.append({
            "ply_number": ply_w, "side": "white",
            "eval_cp_before": 0, "eval_mate_before": None,
            "eval_cp": -100, "eval_mate": None,
            "classification": "Inaccuracy",
        })
        small_loss_moves.append({
            "ply_number": ply_b, "side": "black",
            "eval_cp_before": -100, "eval_mate_before": None,
            "eval_cp": 0, "eval_mate": None,
            "classification": "Inaccuracy",
        })

    # Game B: White has 3x 0 cp Best moves and 1x 400 cp Blunder (total loss = 400 cp)
    blunder_moves = [
        {"ply_number": 1, "side": "white", "eval_cp_before": 0, "eval_mate_before": None, "eval_cp": 0, "eval_mate": None, "classification": "Best"},
        {"ply_number": 2, "side": "black", "eval_cp_before": 0, "eval_mate_before": None, "eval_cp": 0, "eval_mate": None, "classification": "Best"},
        {"ply_number": 3, "side": "white", "eval_cp_before": 0, "eval_mate_before": None, "eval_cp": 0, "eval_mate": None, "classification": "Best"},
        {"ply_number": 4, "side": "black", "eval_cp_before": 0, "eval_mate_before": None, "eval_cp": 0, "eval_mate": None, "classification": "Best"},
        {"ply_number": 5, "side": "white", "eval_cp_before": 0, "eval_mate_before": None, "eval_cp": 0, "eval_mate": None, "classification": "Best"},
        {"ply_number": 6, "side": "black", "eval_cp_before": 0, "eval_mate_before": None, "eval_cp": 0, "eval_mate": None, "classification": "Best"},
        {"ply_number": 7, "side": "white", "eval_cp_before": 0, "eval_mate_before": None, "eval_cp": -400, "eval_mate": None, "classification": "Blunder"},
        {"ply_number": 8, "side": "black", "eval_cp_before": -400, "eval_mate_before": None, "eval_cp": -400, "eval_mate": None, "classification": "Best"},
    ]

    res_small = calculate_game_accuracies(small_loss_moves)
    res_blunder = calculate_game_accuracies(blunder_moves)
    assert res_blunder["white"]["accuracy"] < res_small["white"]["accuracy"]


def test_short_games_1_to_3_moves_do_not_crash():
    """Games of 1, 2, or 3 moves compute cleanly without ZeroDivisionError."""
    for n in (1, 2, 3):
        moves = [
            {
                "ply_number": i + 1,
                "side": "white" if i % 2 == 0 else "black",
                "eval_cp_before": 0,
                "eval_mate_before": None,
                "eval_cp": 0,
                "eval_mate": None,
                "classification": "Best",
            }
            for i in range(n)
        ]
        res = calculate_game_accuracies(moves)
        assert res["white"]["accuracy"] == 100.0
        if n == 1:
            assert res["black"]["accuracy"] is None
            assert res["black"]["acpl"] is None
        else:
            assert res["black"]["accuracy"] == 100.0


def test_all_book_and_forced_game_returns_none():
    """An all-book / forced-move game returns None for accuracy and ACPL."""
    moves = [
        {"ply_number": 1, "side": "white", "eval_cp_before": 20, "eval_mate_before": None, "eval_cp": 20, "eval_mate": None, "classification": "Book Move"},
        {"ply_number": 2, "side": "black", "eval_cp_before": 20, "eval_mate_before": None, "eval_cp": 24, "eval_mate": None, "classification": "Book Move"},
        {"ply_number": 3, "side": "white", "eval_cp_before": 24, "eval_mate_before": None, "eval_cp": 24, "eval_mate": None, "classification": "Forced Move"},
        {"ply_number": 4, "side": "black", "eval_cp_before": 24, "eval_mate_before": None, "eval_cp": 24, "eval_mate": None, "classification": "Forced Move"},
    ]
    res = calculate_game_accuracies(moves)
    assert res["white"]["accuracy"] is None
    assert res["white"]["acpl"] is None
    assert res["white"]["moves_analyzed"] == 0
    assert res["black"]["accuracy"] is None
    assert res["black"]["acpl"] is None
    assert res["black"]["moves_analyzed"] == 0


def test_white_and_black_computed_separately():
    """White playing perfectly and Black blundering yields high White, low Black."""
    moves = [
        {"ply_number": 1, "side": "white", "eval_cp_before": 0, "eval_mate_before": None, "eval_cp": 0, "eval_mate": None, "classification": "Best"},
        {"ply_number": 2, "side": "black", "eval_cp_before": 0, "eval_mate_before": None, "eval_cp": 500, "eval_mate": None, "classification": "Blunder"},
        {"ply_number": 3, "side": "white", "eval_cp_before": 500, "eval_mate_before": None, "eval_cp": 500, "eval_mate": None, "classification": "Best"},
        {"ply_number": 4, "side": "black", "eval_cp_before": 500, "eval_mate_before": None, "eval_cp": 900, "eval_mate": None, "classification": "Mistake"},
    ]
    res = calculate_game_accuracies(moves)
    assert res["white"]["accuracy"] == 100.0
    assert res["black"]["accuracy"] < 30.0


def test_fools_mate_white_low_and_scholars_mate_black_low():
    """Fool's Mate White accuracy is low; Scholar's Mate Black accuracy is low."""
    fools = [
        {"ply_number": 1, "side": "white", "eval_cp_before": 36, "eval_mate_before": None, "eval_cp": -70, "eval_mate": None, "classification": "Inaccuracy"},
        {"ply_number": 2, "side": "black", "eval_cp_before": -70, "eval_mate_before": None, "eval_cp": -63, "eval_mate": None, "classification": "Book Move"},
        {"ply_number": 3, "side": "white", "eval_cp_before": -63, "eval_mate_before": None, "eval_cp": None, "eval_mate": -1, "classification": "Blunder"},
        {"ply_number": 4, "side": "black", "eval_cp_before": None, "eval_mate_before": -1, "eval_cp": None, "eval_mate": 0, "classification": "Best", "fen_after": "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3"},
    ]
    res_fools = calculate_game_accuracies(fools)
    assert res_fools["white"]["accuracy"] < 35.0
    assert res_fools["black"]["accuracy"] == 100.0

    scholars = [
        {"ply_number": 1, "side": "white", "eval_cp_before": 36, "eval_mate_before": None, "eval_cp": 20, "eval_mate": None, "classification": "Book Move"},
        {"ply_number": 2, "side": "black", "eval_cp_before": 20, "eval_mate_before": None, "eval_cp": 24, "eval_mate": None, "classification": "Book Move"},
        {"ply_number": 3, "side": "white", "eval_cp_before": 24, "eval_mate_before": None, "eval_cp": -7, "eval_mate": None, "classification": "Book Move"},
        {"ply_number": 4, "side": "black", "eval_cp_before": -7, "eval_mate_before": None, "eval_cp": 17, "eval_mate": None, "classification": "Book Move"},
        {"ply_number": 5, "side": "white", "eval_cp_before": 17, "eval_mate_before": None, "eval_cp": -35, "eval_mate": None, "classification": "Book Move"},
        {"ply_number": 6, "side": "black", "eval_cp_before": -35, "eval_mate_before": None, "eval_cp": None, "eval_mate": 1, "classification": "Blunder"},
        {"ply_number": 7, "side": "white", "eval_cp_before": None, "eval_mate_before": 1, "eval_cp": None, "eval_mate": 0, "classification": "Best", "fen_after": "r1bqkb1r/pppp1Qpp/2n2n2/4p3/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 0 4"},
    ]
    res_scholars = calculate_game_accuracies(scholars)
    assert res_scholars["white"]["accuracy"] == 100.0
    assert res_scholars["black"]["accuracy"] < 15.0


def test_identical_move_accuracies_match_arithmetic_mean():
    """When every counted move has the same accuracy, old and new aggregates agree."""
    moves = [
        {"ply_number": 1, "side": "white", "eval_cp_before": 0, "eval_mate_before": None, "eval_cp": -100, "eval_mate": None, "classification": "Inaccuracy"},
        {"ply_number": 2, "side": "black", "eval_cp_before": -100, "eval_mate_before": None, "eval_cp": 0, "eval_mate": None, "classification": "Inaccuracy"},
        {"ply_number": 3, "side": "white", "eval_cp_before": 0, "eval_mate_before": None, "eval_cp": -100, "eval_mate": None, "classification": "Inaccuracy"},
        {"ply_number": 4, "side": "black", "eval_cp_before": -100, "eval_mate_before": None, "eval_cp": 0, "eval_mate": None, "classification": "Inaccuracy"},
    ]
    res = calculate_game_accuracies(moves)
    # Single move 0 -> -100 cp: delta_w = 9.095%, acc = 66.2%
    assert res["white"]["accuracy"] == 66.2
    assert res["black"]["accuracy"] == 66.2


def test_report_uses_shared_accuracy_and_acpl():
    """compute_game_performance_report delegates overall accuracy and ACPL to calculate_game_accuracies."""
    moves = [
        {"ply_number": 1, "side": "white", "move_san": "e4", "move_uci": "e2e4", "eval_cp_before": 20, "eval_cp": 20, "classification": "Book Move", "fen_before": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "fen_after": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"},
        {"ply_number": 2, "side": "black", "move_san": "e5", "move_uci": "e7e5", "eval_cp_before": 20, "eval_cp": 20, "classification": "Book Move", "fen_before": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1", "fen_after": "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 2"},
    ]
    direct = calculate_game_accuracies(moves)
    report = generate_game_performance_report({"id": 1, "white": "W", "black": "B"}, moves)
    perf = report["performance"]
    assert perf["white"]["accuracy"] == direct["white"]["accuracy"] is None
    assert perf["white"]["acpl"] == direct["white"]["acpl"] is None
    assert perf["black"]["accuracy"] == direct["black"]["accuracy"] is None
    assert perf["black"]["acpl"] == direct["black"]["acpl"] is None
