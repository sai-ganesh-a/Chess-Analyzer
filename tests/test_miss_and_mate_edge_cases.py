"""Tests for Step 6B: Miss classification & unified mate/win% edge cases."""

from __future__ import annotations

import chess

from app.config import classification_config as cls_cfg
from app.services.analysis_service import (
    _classification_win_percent,
    analyze_game_sequential,
    classify_move,
)
from app.services.engine_service import EngineLine, engine_service


def test_plus_5_to_plus_1_after_opponent_blunder_is_miss():
    """eval +5.00 dropping to +1.00 after the opponent blundered = Miss."""
    res = classify_move(
        cp_before=500,
        cp_after=100,
        played_uci="e2e4",
        best_uci="d2d4",
        is_only_legal_move=False,
        ply_number=21,
        prev_opp_delta_w=20.0,
    )
    assert res == "Miss"


def test_missing_mate_in_2_staying_plus_2_5_is_miss():
    """Missing mate in 2 but staying +2.50 (win% >= 60%) = Miss."""
    res = classify_move(
        cp_before=2980,
        cp_after=250,
        played_uci="e2e4",
        best_uci="d2d4",
        is_only_legal_move=False,
        ply_number=31,
        mate_before=2,
        mate_after=None,
    )
    assert res == "Miss"


def test_missing_mate_and_dropping_to_equal_or_worse_is_blunder():
    """Missing mate in 2 and dropping to equal (0.00) or worse (-1.50) = Blunder."""
    res_equal = classify_move(
        cp_before=2980,
        cp_after=0,
        played_uci="e2e4",
        best_uci="d2d4",
        is_only_legal_move=False,
        ply_number=31,
        mate_before=2,
        mate_after=None,
    )
    assert res_equal == "Blunder"

    res_worse = classify_move(
        cp_before=2980,
        cp_after=-150,
        played_uci="e2e4",
        best_uci="d2d4",
        is_only_legal_move=False,
        ply_number=31,
        mate_before=2,
        mate_after=None,
    )
    assert res_worse == "Blunder"


def test_normal_inaccuracy_without_preceding_opponent_error_stays_inaccuracy():
    """A normal inaccuracy with no preceding opponent error stays Inaccuracy."""
    res_none = classify_move(
        cp_before=150,
        cp_after=50,
        played_uci="e2e4",
        best_uci="d2d4",
        is_only_legal_move=False,
        ply_number=21,
        prev_opp_delta_w=None,
    )
    assert res_none == "Inaccuracy"

    res_small = classify_move(
        cp_before=150,
        cp_after=50,
        played_uci="e2e4",
        best_uci="d2d4",
        is_only_legal_move=False,
        ply_number=21,
        prev_opp_delta_w=2.0,
    )
    assert res_small == "Inaccuracy"


def test_huge_loss_after_opponent_error_remains_blunder():
    """A huge loss (> MISS_MAX_LOSS) remains Blunder even after an opponent error."""
    res = classify_move(
        cp_before=500,
        cp_after=-200,
        played_uci="e2e4",
        best_uci="d2d4",
        is_only_legal_move=False,
        ply_number=21,
        prev_opp_delta_w=25.0,
    )
    assert res == "Blunder"


def test_unified_mate_win_percent_cap():
    """Mate scores map to MATE_WIN_CAP (99.9) and MATE_LOSS_FLOOR (0.1)."""
    assert _classification_win_percent(None, 2) == cls_cfg.MATE_WIN_CAP
    assert _classification_win_percent(None, 0) == cls_cfg.MATE_WIN_CAP
    assert _classification_win_percent(None, -2) == cls_cfg.MATE_LOSS_FLOOR


def test_sequential_analysis_propagates_prev_opp_error_for_miss(monkeypatch):
    """analyze_game_sequential passes opponent's previous delta_w so +5.00 -> +1.00 is Miss."""
    board = chess.Board()
    m1 = chess.Move.from_uci("e2e4")
    fen1_b = board.fen()
    board.push(m1)
    m2 = chess.Move.from_uci("e7e5")
    fen2_b = board.fen()
    board.push(m2)
    m3 = chess.Move.from_uci("g1f3")
    fen3_b = board.fen()

    # Ply 1 (White e4): +20 -> +20
    # Ply 2 (Black e5): +20 -> +500 (from White POV, so Black lost huge win% -> Blunder!)
    # Ply 3 (White Nf3): +500 -> +100 (White drops from +5.00 to +1.00 after Black blunder -> Miss!)
    evals_by_epd = {
        fen1_b.split()[0]: [EngineLine(1, 20, None, "e2e4", "e4", 16, ["e2e4"])],
        fen2_b.split()[0]: [EngineLine(1, 20, None, "d7d5", "d5", 16, ["d7d5"])],
        fen3_b.split()[0]: [EngineLine(1, 500, None, "d2d4", "d4", 16, ["d2d4"])],
    }
    board_after_m3 = chess.Board(fen3_b)
    board_after_m3.push(m3)
    evals_by_epd[board_after_m3.fen().split()[0]] = [
        EngineLine(1, 100, None, "b8c6", "Nc6", 16, ["b8c6"])
    ]

    def fake_analyze_board(b, depth=None, multipv=None, game=None):
        return evals_by_epd[b.fen().split()[0]]

    monkeypatch.setattr(engine_service, "analyze_board", fake_analyze_board)

    results = analyze_game_sequential([
        {"fen_before": fen1_b, "move_uci": "e2e4"},
        {"fen_before": fen2_b, "move_uci": "e7e5"},
        {"fen_before": fen3_b, "move_uci": "g1f3"},
    ])
    assert len(results) == 3
    assert results[1]["classification"] == "Blunder"
    assert results[2]["classification"] == "Miss"


def test_live_analyze_move_and_batch_sequential_parity(client):
    """Running the same game through analyze_game_sequential and /api/analyze_move produces identical labels."""
    import app.services.analysis_service as analysis_svc

    # Game with Book Move -> Book Move -> Blunder (4. Qh5? or similar) -> Miss -> Mistake
    # 1. e4 e5 2. Nf3 f6? (Blunder) 3. d3?! (Miss instead of Nxe5) 4. Nc6 (Best)
    raw_moves = ["e2e4", "e7e5", "g1f3", "f7f6", "d2d3", "b8c6"]
    board = chess.Board()
    game_moves = []
    for uci in raw_moves:
        m = chess.Move.from_uci(uci)
        fen_b = board.fen()
        board.push(m)
        game_moves.append({"fen_before": fen_b, "move_uci": uci})

    try:
        seq_results = analysis_svc.analyze_game_sequential(game_moves, depth=16)
        seq_labels = [r["classification"] for r in seq_results]

        # Simulate live per-move path via /api/analyze_move passing prev_opp_delta_w and allow_book
        live_labels = []
        prev_delta_w = None
        allow_book = True
        for gm in game_moves:
            payload = {
                "fen_before": gm["fen_before"],
                "move_uci": gm["move_uci"],
                "depth": 16,
                "prev_opp_delta_w": prev_delta_w,
                "allow_book": allow_book,
            }
            resp = client.post("/api/analyze_move", json=payload)
            assert resp.status_code == 200
            data = resp.get_json()["data"]
            live_labels.append(data["classification"])
            prev_delta_w = data.get("delta_w")
            allow_book = (data["classification"] == "Book Move")

        assert live_labels == seq_labels
    finally:
        engine_service.shutdown()

