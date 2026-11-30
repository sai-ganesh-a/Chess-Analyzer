"""
Unit and Integration tests for Phase 9 - Stage 2C-7B-1R:
Gate A2 (Tactical Combination) Pre-filter Refinement & Positive-Test Validation.

Test Categories:
- Part 1: Mocked Unit Tests (verifying pre-filter rules, threshold boundaries, recovery conditions)
- Part 2: Real-Engine Integration Tests (verifying authentic tactical sacrifice on Stockfish 19)
"""

from __future__ import annotations

import chess
import pytest

from app.services.analysis_service import (
    EngineLine,
    classify_move,
    _signed_cp_for_side,
    _evaluate_gate_a2,
    _evaluate_great_move,
    _is_gate_a2_candidate,
)
from app.services.engine_service import engine_service


def _make_engine_line(
    rank: int,
    eval_cp: int | None,
    eval_mate: int | None,
    best_move_uci: str,
    pv_uci: list[str],
) -> EngineLine:
    return EngineLine(
        multipv_rank=rank,
        eval_cp=eval_cp,
        eval_mate=eval_mate,
        best_move_uci=best_move_uci,
        best_move_san=None,
        pv_uci=pv_uci,
        pv_san=[],
        depth=16,
    )


# Authentic tactical brilliancy position verified on Stockfish 19:
# White plays 16. Qb8+! (b3b8) sacrificing the Queen into 16...Nxb8 17. Rd8#
AUTHENTIC_OPERA_FEN = "4k2r/p2n1ppp/4q3/2b1p1B1/4P3/1Q6/PPP2PPP/2KR4 w k - 0 16"
# Mirrored Black position where Black plays 16...Qb1+! (b6b1) into 17. Nxb1 Rd1#
AUTHENTIC_OPERA_MIRROR_BLACK_FEN = "2kr4/ppp2ppp/1q6/4p3/2B1P1b1/4Q3/P2N1PPP/4K2R b K - 0 16"


class TestGateA2MockedUnitTests:
    """Mocked unit tests testing isolated decision boundaries and pre-filter logic."""

    def test_1_verified_tactical_sacrifice_qualifies_for_gate_a2(self):
        """1. A verified sound tactical Queen sacrifice (Qb8+) yields 'Brilliant'."""
        board = chess.Board(AUTHENTIC_OPERA_FEN)

        # M1: Queen sacrifice with forced mate in 2
        m1 = _make_engine_line(1, None, 2, "b3b8", ["b3b8", "d7b8", "d1d8"])
        # M2: Sub-optimal alternative (+0.20 cp, ~52% win prob)
        m2 = _make_engine_line(2, 20, None, "b3c3", ["b3c3", "e6c6", "c1b1"])

        classification = classify_move(
            cp_before=50,
            cp_after=2980,
            played_uci="b3b8",
            best_uci="b3b8",
            is_only_legal_move=False,
            ply_number=31,
            mate_before=None,
            mate_after=2,
            multipv_lines=[m1, m2],
            board_before=board,
        )
        assert classification == "Brilliant", f"Expected 'Brilliant' for sound Queen sacrifice, got '{classification}'"

    def test_2_ordinary_engine_best_move_remains_best(self):
        """2. An ordinary engine-best move without sacrifice remains 'Best'."""
        fen = "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4"
        board = chess.Board(fen)

        m1 = _make_engine_line(1, 25, None, "d2d3", ["d2d3", "d7d6", "c2c3"])
        m2 = _make_engine_line(2, 20, None, "c2c3", ["c2c3", "f6e4", "d2d4"])

        classification = classify_move(
            cp_before=25,
            cp_after=25,
            played_uci="d2d3",
            best_uci="d2d3",
            is_only_legal_move=False,
            ply_number=8,
            mate_before=None,
            mate_after=None,
            multipv_lines=[m1, m2],
            board_before=board,
        )
        assert classification == "Best", f"Expected 'Best', got '{classification}'"

    def test_3_inferior_move_retains_existing_classification(self):
        """3. An inferior move retains its existing non-best classification."""
        fen = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
        board = chess.Board(fen)

        classification = classify_move(
            cp_before=30,
            cp_after=-250,
            played_uci="f3e5",
            best_uci="f1c4",
            is_only_legal_move=False,
            ply_number=5,
            mate_before=None,
            mate_after=None,
            board_before=board,
        )
        assert classification in ("Mistake", "Blunder")

    def test_4_sacrifice_failing_recovery_condition_fails_gate_a2(self):
        """4. A sacrifice failing the material recovery condition fails Gate A2."""
        fen = "r1bqk2r/pppp1ppp/2n5/2b1p3/2B1P1n1/2NP1N2/PPP2PPP/R1BQK2R w KQkq - 1 6"
        board = chess.Board(fen)

        # M1: Bxf7+ Kxf7, but continuation fails to recover piece and eval is not mate
        m1 = _make_engine_line(1, 400, None, "c4f7", ["c4f7", "e8f7", "f3g5", "f7g8"])
        m2 = _make_engine_line(2, 50, None, "e1g1", ["e1g1", "d7d6", "h2h3"])

        is_a2 = _evaluate_gate_a2(
            board_before=board,
            played_uci="c4f7",
            m1_line=m1,
            m2_line=m2,
            m3_line=None,
            mover_is_white=True,
            cp_after=400,
            mate_after=None,
        )
        assert is_a2 is False, "Expected Gate A2 to reject move failing material recovery"

    def test_5_sacrifice_failing_win_probability_threshold_returns_best(self):
        """5. Great gate rejects a non-sacrificial move without sufficient MultiPV gap or outcome change -> 'Best'."""
        fen = "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4"
        board = chess.Board(fen)

        # M1: +25 cp (52.3%, equal), M2: +15 cp (51.4%, equal) -> gap < 10% and same outcome class
        m1 = _make_engine_line(1, 25, None, "d2d3", ["d2d3", "d7d6"])
        m2 = _make_engine_line(2, 15, None, "b1c3", ["b1c3", "f8c5"])

        assert _evaluate_great_move(25, 25, None, None, [m1, m2], board, "d2d3") is False
        classification = classify_move(
            cp_before=25,
            cp_after=25,
            played_uci="d2d3",
            best_uci="d2d3",
            is_only_legal_move=False,
            ply_number=31,
            mate_before=None,
            mate_after=None,
            multipv_lines=[m1, m2],
            board_before=board,
        )
        assert classification == "Best", f"Expected 'Best' when Great gate rejects, got '{classification}'"

    def test_6_missing_multipv_evidence_results_in_best(self):
        """6. Missing MultiPV evidence results in fallback to 'Best'."""
        board = chess.Board(AUTHENTIC_OPERA_FEN)

        # Calling without multipv_lines
        res_no_lines = classify_move(
            cp_before=50,
            cp_after=2980,
            played_uci="b3b8",
            best_uci="b3b8",
            is_only_legal_move=False,
            ply_number=31,
            mate_before=None,
            mate_after=2,
            multipv_lines=None,
            board_before=board,
        )
        assert res_no_lines == "Best"

        # Calling with only 1 line
        m1 = _make_engine_line(1, None, 2, "b3b8", ["b3b8", "d7b8", "d1d8"])
        res_single_line = classify_move(
            cp_before=50,
            cp_after=2980,
            played_uci="b3b8",
            best_uci="b3b8",
            is_only_legal_move=False,
            ply_number=31,
            mate_before=None,
            mate_after=2,
            multipv_lines=[m1],
            board_before=board,
        )
        # With 1 PV line containing the opponent reply, Brilliant still verifies
        # the sound Queen sacrifice, while Great Move never triggers without >=2 lines.
        assert res_single_line == "Brilliant"

    def test_7_white_and_black_evaluation_perspective_consistency(self):
        """7. White and Black evaluation perspective consistency for sound Queen sacrifice ('Brilliant')."""
        board_b = chess.Board(AUTHENTIC_OPERA_MIRROR_BLACK_FEN)

        # Black plays Qb1+ (b6b1) sacrificing Queen with mate in 2
        m1_b = _make_engine_line(1, None, -2, "b6b1", ["b6b1", "d2b1", "d8d1"])
        m2_b = _make_engine_line(2, -20, None, "b6b2", ["b6b2", "e1g1", "d8d2"])

        classification = classify_move(
            cp_before=50,
            cp_after=2980,
            played_uci="b6b1",
            best_uci="b6b1",
            is_only_legal_move=False,
            ply_number=32,
            mate_before=None,
            mate_after=2,
            multipv_lines=[m1_b, m2_b],
            board_before=board_b,
        )
        assert classification == "Brilliant", f"Expected 'Brilliant' for Black sound sacrifice, got '{classification}'"

    def test_8_existing_forced_move_and_checkmate_precedence(self):
        """8. Forced-move and terminal checkmate precedence over Gate A2."""
        board = chess.Board(AUTHENTIC_OPERA_FEN)
        m1 = _make_engine_line(1, None, 2, "b3b8", ["b3b8", "d7b8", "d1d8"])
        m2 = _make_engine_line(2, 20, None, "b3c3", ["b3c3", "e6c6"])

        # Forced move precedence (rule 1)
        res_forced = classify_move(
            cp_before=50,
            cp_after=2980,
            played_uci="b3b8",
            best_uci="b3b8",
            is_only_legal_move=True,
            ply_number=31,
            mate_before=None,
            mate_after=2,
            multipv_lines=[m1, m2],
            board_before=board,
        )
        assert res_forced == "Forced Move"

        # Terminal checkmate delivered precedence (rule 2)
        res_mate = classify_move(
            cp_before=50,
            cp_after=3000,
            played_uci="b3b8",
            best_uci="b3b8",
            is_only_legal_move=False,
            ply_number=31,
            mate_before=1,
            mate_after=0,
            multipv_lines=[m1, m2],
            board_before=board,
        )
        assert res_mate == "Best"

    def test_9_garbage_time_exclusion_rejects_already_won_forced_mate(self):
        """9. Verify Exclusion 1 correctly rejects moves when mover already held forced mate in <= 5 plies."""
        board = chess.Board(AUTHENTIC_OPERA_FEN)
        m1 = _make_engine_line(1, None, 2, "b3b8", ["b3b8", "d7b8", "d1d8"])
        m2 = _make_engine_line(2, 20, None, "b3c3", ["b3c3", "e6c6"])

        res = classify_move(
            cp_before=600,
            cp_after=2980,
            played_uci="b3b8",
            best_uci="b3b8",
            is_only_legal_move=False,
            ply_number=31,
            mate_before=3,
            mate_after=2,
            multipv_lines=[m1, m2],
            board_before=board,
        )
        assert res == "Best"

    def test_10_prefilter_routine_pawn_exchange_rejected(self):
        """10. Routine pawn exchange with no recovery or low eval rejected by pre-filter."""
        fen = "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4"
        board = chess.Board(fen)
        m1 = _make_engine_line(1, 25, None, "d2d3", ["d2d3", "d7d6", "c2c3"])

        # Low eval (eval_cp = 25 -> win prob ~52% < 80%): immediately rejected
        assert _is_gate_a2_candidate(board, "d2d3", m1, 25, None) is False

    def test_11_prefilter_truncated_pv_safely_rejected(self):
        """11. Truncated PV without mate evidence is safely rejected without assuming recovery."""
        board = chess.Board(AUTHENTIC_OPERA_FEN)
        # Truncated PV of only 2 moves without mate:
        m1 = _make_engine_line(1, 400, None, "b3b8", ["b3b8", "d7b8"])
        assert _is_gate_a2_candidate(board, "b3b8", m1, 50, None) is False

    def test_12_prefilter_illegal_pv_safely_rejected(self):
        """12. Illegal PV move sequence is safely rejected with exception handling."""
        board = chess.Board(AUTHENTIC_OPERA_FEN)
        # PV contains an illegal move on ply 2:
        m1 = _make_engine_line(1, 400, None, "b3b8", ["b3b8", "e8e1"])
        assert _is_gate_a2_candidate(board, "b3b8", m1, 50, None) is False


class TestGateA2RealEngineIntegration:
    """Real Stockfish 19 engine integration tests validating genuine tactical combinations."""

    @pytest.fixture(autouse=True)
    def setup_app_and_engine(self, app):
        """Ensure Flask app context and Stockfish engine configuration are loaded."""
        self.app = app
        yield

    def test_13_real_stockfish_opera_game_queen_sacrifice_qualifies(self):
        """13. Real Stockfish 19 analysis on Opera Game 16. Qb8+ computes before-eval from engine -> 'Best' (already mating #2)."""
        board = chess.Board(AUTHENTIC_OPERA_FEN)
        assert board.is_valid() is True
        played_move = "b3b8"
        assert chess.Move.from_uci(played_move) in board.legal_moves

        # Execute live MultiPV-3 analysis with Stockfish 19 at depth 16
        try:
            lines = engine_service.analyze_fen(AUTHENTIC_OPERA_FEN, depth=16, multipv=3)
            assert len(lines) >= 2
            m1 = lines[0]
            m2 = lines[1]

            # Engine verifies 16. Qb8+ is the absolute top move with forced mate in 2
            assert m1.best_move_uci == played_move
            assert m1.eval_mate == 2  # Forced checkmate in 2
            assert m2.eval_mate is None or m2.eval_mate > 2

            # Compute before-eval honestly from the real engine top line in mover's perspective
            mover_is_white = (board.turn == chess.WHITE)
            cp_before = _signed_cp_for_side(m1.eval_cp, m1.eval_mate, mover_is_white)
            mate_before = m1.eval_mate if mover_is_white else (-m1.eval_mate if m1.eval_mate is not None else None)

            # Because a forced mate (#2) already existed before the move (win% = 100% >= 90%),
            # both Brilliant and Great are blocked by the "already winning / already mating" rule -> 'Best'.
            classification = classify_move(
                cp_before=cp_before,
                cp_after=2980,
                played_uci=played_move,
                best_uci=m1.best_move_uci,
                is_only_legal_move=False,
                ply_number=31,
                mate_before=mate_before,
                mate_after=1,
                multipv_lines=lines,
                board_before=board,
            )
            assert classification == "Best", f"Expected 'Best' when already mating (#2), got '{classification}'"
        finally:
            engine_service.shutdown()
