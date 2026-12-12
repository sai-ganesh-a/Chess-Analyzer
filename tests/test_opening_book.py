"""Tests for Step 5: real EPD opening book detection and Book Move classification."""

from __future__ import annotations

import chess

from app.services.analysis_service import analyze_game_sequential, classify_move
from app.services.engine_service import engine_service
from app.services.opening_service import (
    identify_opening_from_fen,
    identify_opening_from_moves,
    is_book_position,
)


def test_transposition_recognized_as_book_and_same_opening():
    """Two different move orders reaching the same position match the same EPD book entry."""
    order_a = ["d2d4", "g8f6", "c2c4", "e7e6", "b1c3"]
    order_b = ["c2c4", "e7e6", "b1c3", "g8f6", "d2d4"]

    b_a = chess.Board()
    for uci in order_a:
        b_a.push_uci(uci)

    b_b = chess.Board()
    for uci in order_b:
        b_b.push_uci(uci)

    assert is_book_position(b_a.fen()) is True
    assert is_book_position(b_b.fen()) is True
    assert identify_opening_from_fen(b_a.fen()) == identify_opening_from_fen(b_b.fen())
    assert identify_opening_from_moves(order_a) == identify_opening_from_moves(order_b)

    # classify_move treats the transposing move as Book Move
    cls = classify_move(
        cp_before=25,
        cp_after=20,
        played_uci="d2d4",
        best_uci="g1f3",
        is_only_legal_move=False,
        ply_number=5,
        fen_after=b_b.fen(),
    )
    assert cls == "Book Move"


def test_random_early_weak_move_is_not_book():
    """A random early weak move not in the dataset is classified by eval, not Book."""
    board = chess.Board()
    for uci in ("e2e4", "e7e5", "f1c4"):
        board.push_uci(uci)
    # 2... h5 is not a book move
    board.push_uci("h7h5")
    assert is_book_position(board.fen()) is False

    cls = classify_move(
        cp_before=20,
        cp_after=15,
        played_uci="h7h5",
        best_uci="g8f6",
        is_only_legal_move=False,
        ply_number=4,
        fen_after=board.fen(),
    )
    assert cls != "Book Move"


def test_fools_mate_1_f3_classified_by_evaluation_not_book():
    """1. f3 is in opening_book.json (Barnes Opening A00); with BOOK_MAX_WIN_LOSS=20.0,
    normal ~10% loss is Book Move, while a >20% loss in book is classified by evaluation."""
    board = chess.Board()
    board.push_uci("f2f3")
    cls_normal = classify_move(
        cp_before=34,
        cp_after=-73,
        played_uci="f2f3",
        best_uci="e2e4",
        is_only_legal_move=False,
        ply_number=1,
        fen_after=board.fen(),
    )
    assert cls_normal == "Book Move"

    # A severe >20% win% drop is still not masked by Book Move
    cls_blunder = classify_move(
        cp_before=34,
        cp_after=-260,
        played_uci="f2f3",
        best_uci="e2e4",
        is_only_legal_move=False,
        ply_number=1,
        fen_after=board.fen(),
    )
    assert cls_blunder != "Book Move"
    assert cls_blunder == "Blunder"


def test_moves_after_leaving_book_are_never_book_again(app):
    """Once a game leaves the opening book, later moves are never Book Move even if they transpose back."""
    # 1. e4 e5 (in book) -> 2. a3 (leaves book) -> 2... Nc6 (transposes to a3 + Nc6? No, let's do 2. Bc4 Bc5 3. a3 Nc6 or 2. h3 Nc6 3. Nf3 Nf6)
    # Specifically: 1. e4 e5 2. c3 (in book) -> 2... h6 (not in book, leaves book) -> 3. Nf3 (even if 1.e4 e5 2.c3 h6 3.Nf3 were in book, it cannot re-enter;
    # better: 1. e4 e5 2. a3 (Wait: 1. e4 e5 2. a3? Let's test 1. Nf3 d5 2. h3 c5 3. d4 - or test allow_book=False directly AND sequential!)
    moves_uci = ["e2e4", "e7e5", "h2h3", "b8c6", "g1f3", "g8f6"]
    board = chess.Board()
    payloads = []
    for uci in moves_uci:
        fb = board.fen()
        board.push_uci(uci)
        payloads.append({"fen_before": fb, "move_uci": uci})

    with app.app_context():
        try:
            res = analyze_game_sequential(payloads, depth=6)
            assert res[0]["classification"] == "Book Move"  # 1. e4
            assert res[1]["classification"] == "Book Move"  # 1... e5
            assert res[2]["classification"] != "Book Move"  # 2. h3 leaves book
            for later in res[3:]:
                assert later["classification"] != "Book Move"
        finally:
            engine_service.shutdown()


def test_book_max_ply_cap_enforced():
    """Moves beyond book_max_ply are never classified as Book Move."""
    board = chess.Board()
    board.push_uci("e2e4")
    cls = classify_move(
        cp_before=30,
        cp_after=30,
        played_uci="e2e4",
        best_uci="e2e4",
        is_only_legal_move=False,
        ply_number=31,
        fen_after=board.fen(),
        book_max_ply=30,
    )
    assert cls == "Best"


def test_ruy_lopez_is_c60_and_sicilian_2_nf3_identified(client):
    """1. e4 e5 2. Nf3 Nc6 3. Bb5 must be C60, and 1. e4 c5 2. Nf3 must identify Sicilian Defense."""
    b_ruy = chess.Board()
    for san in ("e4", "e5", "Nf3", "Nc6", "Bb5"):
        b_ruy.push_san(san)
    ruy = identify_opening_from_fen(b_ruy.fen())
    assert ruy is not None
    assert ruy["eco"] == "C60"
    assert ruy["name"] == "Ruy Lopez"

    b_sic = chess.Board()
    for san in ("e4", "c5", "Nf3"):
        b_sic.push_san(san)
    sic = identify_opening_from_fen(b_sic.fen())
    assert sic is not None
    assert sic["name"] == "Sicilian Defense"

    try:
        resp = client.post("/api/analyze", json={"fen": b_sic.fen()})
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["opening"]["name"] == "Sicilian Defense"
    finally:
        engine_service.shutdown()
