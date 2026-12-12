"""Tests for Step 9B: trivial recapture gate & calibrated thresholds."""

from __future__ import annotations

import chess

from app.services.analysis_service import EngineLine, _is_trivial_recapture, classify_move


def _line(rank: int, eval_cp: int, best_uci: str) -> EngineLine:
    return EngineLine(
        multipv_rank=rank,
        eval_cp=eval_cp,
        eval_mate=None,
        best_move_uci=best_uci,
        best_move_san=None,
        pv_uci=[best_uci],
        pv_san=[],
        depth=16,
    )


def test_bxe4_recapturing_knight_after_nxe4_is_trivial_and_not_great():
    """Bxe4 (bishop takes knight) after ...Nxe4 on e4 is a trivial recapture -> Best, not Great Move."""
    # Caro-Kann line: 1. d4 c6 2. e4 d5 3. Nc3 Nd7 4. Nf3 dxe4 5. Nxe4 Ngf6 6. Bd3 Nxe4 7. Bxe4
    board = chess.Board()
    for san in ["d4", "c6", "e4", "d5", "Nc3", "Nd7", "Nf3", "dxe4", "Nxe4", "Ngf6", "Bd3", "Nxe4"]:
        board.push_san(san)

    bxe4_uci = board.parse_san("Bxe4").uci()
    assert _is_trivial_recapture(board, bxe4_uci) is True

    m1 = _line(1, 20, bxe4_uci)
    m2 = _line(2, -300, "d3e2")  # huge gap; without recapture gate this would be Great Move

    label = classify_move(
        cp_before=20,
        cp_after=20,
        played_uci=bxe4_uci,
        best_uci=bxe4_uci,
        is_only_legal_move=False,
        ply_number=13,
        multipv_lines=[m1, m2],
        board_before=board,
    )
    assert label == "Best"


def test_qxa8_recapturing_bishop_after_bxa8_is_trivial_and_not_great():
    """Qxa8 (queen takes bishop) after Bxa8 on a8 is a trivial recapture -> Best, not Great Move."""
    board = chess.Board()
    for san in [
        "d4", "c6", "e4", "d5", "Nc3", "Nd7", "Nf3", "dxe4", "Nxe4", "Ngf6",
        "Bd3", "Nxe4", "Bxe4", "Nf6", "Qd3", "Bg4", "Ne5", "Bh5", "Nxc6", "bxc6",
        "Bxc6+", "Nd7", "Bxa8",
    ]:
        board.push_san(san)

    qxa8_uci = board.parse_san("Qxa8").uci()
    assert _is_trivial_recapture(board, qxa8_uci) is True

    m1 = _line(1, -40, qxa8_uci)
    m2 = _line(2, 400, "d8a8")  # Black POV: m1 is -40cp (better for Black), m2 is +400cp

    label = classify_move(
        cp_before=-40,
        cp_after=-40,
        played_uci=qxa8_uci,
        best_uci=qxa8_uci,
        is_only_legal_move=False,
        ply_number=24,
        multipv_lines=[m1, m2],
        board_before=board,
    )
    assert label == "Best"


def test_bxc6_capturing_pawn_after_bxc6_can_still_be_great():
    """Bxc6+ capturing a pawn on c6 after ...bxc6 is NOT a trivial recapture -> can be Great Move."""
    board = chess.Board()
    for san in [
        "d4", "c6", "e4", "d5", "Nc3", "Nd7", "Nf3", "dxe4", "Nxe4", "Ngf6",
        "Bd3", "Nxe4", "Bxe4", "Nf6", "Qd3", "Bg4", "Ne5", "Bh5", "Nxc6", "bxc6",
    ]:
        board.push_san(san)

    bxc6_uci = board.parse_san("Bxc6+").uci()
    assert _is_trivial_recapture(board, bxc6_uci) is False

    m1 = _line(1, 150, bxc6_uci)
    m2 = _line(2, -50, "e4d5")  # >= 10% win% gap

    label = classify_move(
        cp_before=150,
        cp_after=150,
        played_uci=bxc6_uci,
        best_uci=bxc6_uci,
        is_only_legal_move=False,
        ply_number=21,
        multipv_lines=[m1, m2],
        board_before=board,
    )
    assert label == "Great Move"


def test_great_move_disallowed_below_50_win_before():
    """A Great-qualifying move from ~45% win% (cp_before=-55) classifies as Best."""
    board = chess.Board()
    board.push_san("e4")
    board.push_san("e5")
    move_uci = board.parse_san("Nf3").uci()

    m1 = _line(1, -55, move_uci)     # ~44.95% win% (< GREAT_MIN_WIN_BEFORE 50.0)
    m2 = _line(2, -300, "d2d3")      # large gap

    label = classify_move(
        cp_before=-55,
        cp_after=-55,
        played_uci=move_uci,
        best_uci=move_uci,
        is_only_legal_move=False,
        ply_number=3,
        multipv_lines=[m1, m2],
        board_before=board,
    )
    assert label == "Best"


def test_great_move_allowed_at_55_win_before():
    """A Great-qualifying move from ~55% win% (cp_before=55) stays Great Move."""
    board = chess.Board()
    board.push_san("e4")
    board.push_san("e5")
    move_uci = board.parse_san("Nf3").uci()

    m1 = _line(1, 55, move_uci)      # ~55.05% win% (>= GREAT_MIN_WIN_BEFORE 50.0)
    m2 = _line(2, -150, "d2d3")      # >= 10% win% gap

    label = classify_move(
        cp_before=55,
        cp_after=55,
        played_uci=move_uci,
        best_uci=move_uci,
        is_only_legal_move=False,
        ply_number=3,
        multipv_lines=[m1, m2],
        board_before=board,
    )
    assert label == "Great Move"
