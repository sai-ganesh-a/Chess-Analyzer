"""Tests for Step 6A: classification_config, Brilliant Move, and Great Move."""

from __future__ import annotations

import chess

from app.config import classification_config as cls_cfg
from app.services.analysis_service import classify_move
from app.services.engine_service import EngineLine


def _line(rank: int, eval_cp: int | None, eval_mate: int | None, best_uci: str, pv: list[str]) -> EngineLine:
    return EngineLine(
        multipv_rank=rank,
        eval_cp=eval_cp,
        eval_mate=eval_mate,
        best_move_uci=best_uci,
        best_move_san=None,
        pv_uci=pv,
        pv_san=[],
        depth=16,
    )


def test_qxf7_sound_sacrifice_is_brilliant():
    """Sound Qxf7+ sacrifice (lose >= 200 cp after Kxf7, win% before < 90, after >= 50) -> Brilliant."""
    # Position where White plays Qxf7+ (c4f7) into Kxf7 (e8f7), sacrificing Q for P (+900 - 100 = 800 cp deficit)
    # with win% before ~60% (cp=+110) and win% after ~75% (cp=+300)
    fen = "r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 1"
    # Place White Queen on c4? Use a legal Qxf7+ position:
    fen_qxf7 = "r1bqk2r/pppp1ppp/2n2n2/2b1p3/2Q1P3/5N2/PPPP1PPP/RNB1K2R w KQkq - 0 1"
    board = chess.Board(fen_qxf7)
    # Remove c4 bishop so c4f7 is legal Queen sacrifice on f7! (f7 is defended by King on e8)
    m1 = _line(1, 300, None, "c4f7", ["c4f7", "e8f7", "f3g5", "f7g8"])
    m2 = _line(2, 50, None, "b1c3", ["b1c3", "d7d6"])

    cls = classify_move(
        cp_before=110,       # win% ~ 60% (< 90%)
        cp_after=300,        # win% ~ 75% (>= 50%, delta_w = 0 <= 2.0%)
        played_uci="c4f7",
        best_uci="c4f7",
        is_only_legal_move=False,
        ply_number=11,
        multipv_lines=[m1, m2],
        board_before=board,
        opp_best_uci="e8f7",
    )
    assert cls == "Brilliant"


def test_hanging_piece_for_nothing_is_not_brilliant():
    """Hanging a piece for nothing (win% drops or < 50%) is Blunder/Mistake, never Brilliant."""
    fen = "r1bqk2r/pppp1ppp/2n2n2/2b1p3/2Q1P3/5N2/PPPP1PPP/RNB1K2R w KQkq - 0 1"
    board = chess.Board(fen)
    cls = classify_move(
        cp_before=50,
        cp_after=-700,
        played_uci="c4f7",
        best_uci="b1c3",
        is_only_legal_move=False,
        ply_number=11,
        board_before=board,
        opp_best_uci="e8f7",
    )
    assert cls == "Blunder"


def test_only_move_defense_is_great_move():
    """An only-move defense (win% gap >= 10%, win% before < 90%) is Great Move."""
    fen = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"
    board = chess.Board(fen)
    m1 = _line(1, 0, None, "d1d8", ["d1d8"])      # 50.0%
    m2 = _line(2, -300, None, "g1f1", ["g1f1"])   # 24.9% -> gap = 25.1% >= 10%

    cls = classify_move(
        cp_before=0,
        cp_after=0,
        played_uci="d1d8",
        best_uci="d1d8",
        is_only_legal_move=False,
        ply_number=40,
        multipv_lines=[m1, m2],
        board_before=board,
    )
    assert cls == "Great Move"


def test_outcome_change_is_great_move():
    """Best move that changes outcome class from equal (50%) to winning (>60%) is Great Move."""
    fen = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"
    board = chess.Board(fen)
    m1 = _line(1, 150, None, "d1d8", ["d1d8"])   # 63.5% (winning)
    m2 = _line(2, 100, None, "g1f1", ["g1f1"])   # 59.1% (gap < 10%, but outcome changed!)

    cls = classify_move(
        cp_before=0,     # 50.0% (equal)
        cp_after=150,    # 63.5% (winning)
        played_uci="d1d8",
        best_uci="d1d8",
        is_only_legal_move=False,
        ply_number=40,
        multipv_lines=[m1, m2],
        board_before=board,
    )
    assert cls == "Great Move"


def test_same_move_in_already_winning_position_is_only_best():
    """When win% before >= 90%, neither Brilliant nor Great is allowed (only Best)."""
    fen = "r1bqk2r/pppp1ppp/2n2n2/2b1p3/2Q1P3/5N2/PPPP1PPP/RNB1K2R w KQkq - 0 1"
    board = chess.Board(fen)
    m1 = _line(1, 800, None, "c4f7", ["c4f7", "e8f7"])  # win% ~ 95% >= 90%
    m2 = _line(2, 100, None, "b1c3", ["b1c3"])

    cls = classify_move(
        cp_before=800,   # win% ~ 95.0% >= 90%
        cp_after=800,
        played_uci="c4f7",
        best_uci="c4f7",
        is_only_legal_move=False,
        ply_number=25,
        multipv_lines=[m1, m2],
        board_before=board,
        opp_best_uci="e8f7",
    )
    assert cls == "Best"


def test_classification_config_constants_exposed():
    assert cls_cfg.EXCELLENT_MAX_WIN_LOSS == 3.0
    assert cls_cfg.GOOD_MAX_WIN_LOSS == 6.0
    assert cls_cfg.INACCURACY_MAX_WIN_LOSS == 10.0
    assert cls_cfg.MISTAKE_MAX_WIN_LOSS == 25.0
    assert cls_cfg.MISS_MIN_WIN_BEFORE == 30.0
    assert cls_cfg.MISS_MIN_LOSS == 8.0
    assert cls_cfg.BOOK_MAX_WIN_LOSS == 20.0
    assert cls_cfg.GREAT_GAP == 10.0
    assert cls_cfg.GREAT_MIN_WIN_BEFORE == 50.0
    assert cls_cfg.GREAT_MAX_WIN_BEFORE == 90.0
    assert cls_cfg.BRILLIANT_MAX_LOSS == 2.0
    assert cls_cfg.BRILLIANT_MAX_WIN_BEFORE == 90.0
    assert cls_cfg.BRILLIANT_MIN_WIN_AFTER == 50.0
    assert cls_cfg.SACRIFICE_MIN_CP == 200


def test_missing_or_incomplete_multipv_never_returns_great():
    """Great Move must never be returned when multipv_lines is None or has < 2 lines."""
    fen = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"
    board = chess.Board(fen)

    cls_none = classify_move(
        cp_before=0,
        cp_after=350,
        played_uci="d1d8",
        best_uci="d1d8",
        is_only_legal_move=False,
        ply_number=40,
        multipv_lines=None,
        board_before=board,
    )
    assert cls_none == "Best"

    m1 = _line(1, 350, None, "d1d8", ["d1d8"])
    cls_one = classify_move(
        cp_before=0,
        cp_after=350,
        played_uci="d1d8",
        best_uci="d1d8",
        is_only_legal_move=False,
        ply_number=40,
        multipv_lines=[m1],
        board_before=board,
    )
    assert cls_one == "Best"


def test_sound_sacrifice_with_small_multipv_gap_is_still_brilliant():
    """A sound sacrifice with a small MultiPV gap (< GREAT_GAP) is still 'Brilliant'."""
    fen = "r1bqkb1r/pp1n1pp1/2p1pn1p/6N1/2PP4/3B1N2/PP3PPP/R1BQ1RK1 w kq - 0 8"
    board = chess.Board(fen)
    m1 = _line(1, 378, None, "g5e6", ["g5e6", "f7e6"])
    m2 = _line(2, 360, None, "d3g6", ["d3g6", "e8e7"])  # gap ~ 1.1% < GREAT_GAP

    cls = classify_move(
        cp_before=100,
        cp_after=378,
        played_uci="g5e6",
        best_uci="g5e6",
        is_only_legal_move=False,
        ply_number=15,
        multipv_lines=[m1, m2],
        board_before=board,
    )
    assert cls == "Brilliant"


def test_sacrifice_below_brilliant_min_win_after_is_not_brilliant():
    """A sacrifice that leaves the mover below BRILLIANT_MIN_WIN_AFTER (50%) is not Brilliant."""
    fen = "r1bqkb1r/pp1n1pp1/2p1pn1p/6N1/2PP4/3B1N2/PP3PPP/R1BQ1RK1 w kq - 0 8"
    board = chess.Board(fen)
    m1 = _line(1, -200, None, "g5e6", ["g5e6", "f7e6"])  # win% ~ 32.4% < 50%
    m2 = _line(2, -250, None, "g5f3", ["g5f3"])

    cls = classify_move(
        cp_before=-200,
        cp_after=-200,
        played_uci="g5e6",
        best_uci="g5e6",
        is_only_legal_move=False,
        ply_number=15,
        multipv_lines=[m1, m2],
        board_before=board,
    )
    assert cls != "Brilliant"
