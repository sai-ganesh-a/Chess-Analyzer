"""Unit tests for checkmate display and evaluation formatting helpers."""

from app.utils.eval_utils import (
    checkmate_winner_from_fen,
    eval_bar_percentage,
    format_eval,
)

SCHOLARS_MATE_FINAL_FEN = "r1bqkb1r/pppp1Qpp/2n2n2/4p3/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 0 4"
FOOLS_MATE_FINAL_FEN = "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3"


def test_checkmate_winner_from_fen_scholars_mate():
    assert checkmate_winner_from_fen(SCHOLARS_MATE_FINAL_FEN) == "white"


def test_checkmate_winner_from_fen_fools_mate():
    assert checkmate_winner_from_fen(FOOLS_MATE_FINAL_FEN) == "black"


def test_checkmate_winner_from_fen_invalid():
    assert checkmate_winner_from_fen(None) is None
    assert checkmate_winner_from_fen("") is None
    assert checkmate_winner_from_fen("invalid") is None


def test_format_eval_checkmate_never_returns_hash_zero():
    assert format_eval(None, 0, fen=SCHOLARS_MATE_FINAL_FEN) == "1-0"
    assert format_eval(None, 0, fen=FOOLS_MATE_FINAL_FEN) == "0-1"
    assert format_eval(None, 0) == "Checkmate"
    assert format_eval(None, 0) != "#0"


def test_format_eval_mate_in_n_and_cp():
    assert format_eval(None, 3) == "#3"
    assert format_eval(None, -2) == "#-2"
    assert format_eval(150, None) == "+1.50"
    assert format_eval(-75, None) == "-0.75"
    assert format_eval(0, None) == "0.00"
    assert format_eval(None, None) == "0.00"


def test_eval_bar_percentage_checkmate_and_normal():
    assert eval_bar_percentage(None, 0, fen=SCHOLARS_MATE_FINAL_FEN) == 100.0
    assert eval_bar_percentage(None, 0, fen=FOOLS_MATE_FINAL_FEN) == 0.0
    assert eval_bar_percentage(None, 0) == 50.0
    assert eval_bar_percentage(None, 2) == 100.0
    assert eval_bar_percentage(None, -2) == 0.0
    assert eval_bar_percentage(0, None) == 50.0
    assert eval_bar_percentage(100, None) == 55.0
    assert eval_bar_percentage(-100, None) == 45.0
