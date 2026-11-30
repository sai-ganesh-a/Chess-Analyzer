"""
Unit and Integration tests for Phase 9 - Stage 2C-7B-2:
Gate A1 (Persistent Positional Sacrifice) Implementation & Verification.

Test Categories:
- Part 1: Mocked Unit Tests (decision boundaries, stability, recovery rejection, exclusions, parity)
- Part 2: Real-Engine Integration Tests (authentic Caro-Kann knight sacrifice on Stockfish 19)
"""

from __future__ import annotations

import chess
import chess.engine
import pytest

from app.services.analysis_service import (
    EngineLine,
    classify_move,
    _signed_cp_for_side,
    _evaluate_great_move,
    _evaluate_gate_a1,
    _evaluate_gate_a2,
    _is_gate_a1_candidate,
    _is_gate_a2_candidate,
)
from app.services.engine_service import EngineService, engine_service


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


# Authentic positional piece sacrifice verified on Stockfish 19:
# Caro-Kann Defense (Kasparov / Deep Blue structural thematic):
# White plays 8. Nxe6!! (g5e6) sacrificing the Knight for a pawn into 8...fxe6 9. Bg6+ Ke7.
# White maintains permanent dark-square domination and king displacement with persistent -200 cp deficit.
# Stockfish 19 at depth 16: M1 = g5e6 (+378 cp, 80.1%), M2 = g5e4 (+120 cp, 60.9%), Delta CP = 258 cp, Delta W = 19.2%.
AUTHENTIC_CARO_KANN_A1_FEN = "r1bqkb1r/pp1n1pp1/2p1pn1p/6N1/2PP4/3B1N2/PP3PPP/R1BQ1RK1 w kq - 0 8"

# Mirrored Black position (colors reversed, ranks inverted):
# Black plays 8...Nxe3!! (g4e3) sacrificing the Knight for a pawn into 9...fxe3 10...Bg3+ Ke2.
AUTHENTIC_CARO_KANN_A1_MIRROR_BLACK_FEN = "r1bq1rk1/pp3ppp/3b1n2/2pp4/6n1/2P1PN1P/PP1N1PP1/R1BQKB1R b KQ - 0 8"

# Authentic Opera Game tactical sacrifice for Gate A2 regression protection:
AUTHENTIC_OPERA_FEN = "4k2r/p2n1ppp/4q3/2b1p1B1/4P3/1Q6/PPP2PPP/2KR4 w k - 0 16"


class TestGateA1MockedUnitTests:
    """Mocked unit tests testing isolated decision boundaries and Gate A1 rules."""

    def test_1_verified_persistent_positional_sacrifice_qualifies(self):
        """1. A verified sound positional sacrifice (Delta-M <= -200 cp) yields 'Brilliant'."""
        board = chess.Board(AUTHENTIC_CARO_KANN_A1_FEN)

        # M1: 8. Nxe6 (g5e6) sacrificing Knight: Delta M2 = -200 cp, Delta M4 = -200 cp, +378 cp eval (~80.1% win prob)
        m1 = _make_engine_line(1, 378, None, "g5e6", ["g5e6", "f7e6", "d3g6", "e8e7", "c1f4", "d8a5"])
        # M2: 8. Ne4 (g5e4) +120 cp (~60.9% win prob) -> Delta W = 19.2% >= 15%, Delta CP = 258 cp >= 150 cp
        m2 = _make_engine_line(2, 120, None, "g5e4", ["g5e4", "f6e4", "d3e4", "d7f6", "e4d3", "f8d6"])
        # M3: 8. Nh3 (g5h3) +9 cp (~50.9% win prob) -> Delta W1,3 = 29.2% >= 15%
        m3 = _make_engine_line(3, 9, None, "g5h3", ["g5h3", "f8d6", "c1f4", "d8c7", "f4d6", "c7d6"])

        classification = classify_move(
            cp_before=40,
            cp_after=378,
            played_uci="g5e6",
            best_uci="g5e6",
            is_only_legal_move=False,
            ply_number=15,
            mate_before=None,
            mate_after=None,
            multipv_lines=[m1, m2, m3],
            board_before=board,
        )
        assert classification == "Brilliant", f"Expected 'Brilliant' for sound sacrifice, got '{classification}'"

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

    def test_3_temporary_sacrifice_with_recovery_fails_gate_a1(self):
        """3. A sacrifice where material is recovered by T4 does NOT qualify under Gate A1."""
        board = chess.Board(AUTHENTIC_CARO_KANN_A1_FEN)

        # M1 line has recovery by T4 (Delta M4 = 0), so Gate A1 rejects it (it belongs to Gate A2 if W1 >= 80%)
        m1_recovered = _make_engine_line(1, 150, None, "d3h7", ["d3h7", "g8h7", "f3g5", "h7g8"])
        m2 = _make_engine_line(2, -20, None, "g5e4", ["g5e4", "f6e4", "d3e4"])

        is_a1_recovered = _evaluate_gate_a1(
            board_before=board,
            played_uci="d3h7",
            m1_line=m1_recovered,
            m2_line=m2,
            m3_line=None,
            mover_is_white=True,
            cp_after=150,
            mate_after=None,
        )
        assert is_a1_recovered is False, "Recovered material must fail Gate A1 persistent sacrifice requirement"

    def test_4_insufficient_win_prob_gap_fails_gate_a1(self):
        """4. Small MultiPV gap (< GREAT_GAP) without outcome change is rejected by Great gate -> 'Best'."""
        fen = "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4"
        board = chess.Board(fen)

        # Non-sacrificial best move: M1 +200 cp (67.6%, winning), M2 +150 cp (63.5%, winning) -> gap ~4.1% < 10%
        m1 = _make_engine_line(1, 200, None, "d2d3", ["d2d3", "d7d6"])
        m2 = _make_engine_line(2, 150, None, "b1c3", ["b1c3", "f8c5"])

        assert _evaluate_great_move(40, 200, None, None, [m1, m2], board, "d2d3") is False
        classification = classify_move(
            cp_before=40,
            cp_after=200,
            played_uci="d2d3",
            best_uci="d2d3",
            is_only_legal_move=False,
            ply_number=15,
            mate_before=None,
            mate_after=None,
            multipv_lines=[m1, m2],
            board_before=board,
        )
        assert classification == "Best", f"Expected 'Best' when Delta-W < GREAT_GAP, got '{classification}'"

    def test_5_insufficient_centipawn_gap_fails_gate_a1(self):
        """5. Delta-CP < 150 cp fails Gate A1 uniqueness requirement."""
        board = chess.Board(AUTHENTIC_CARO_KANN_A1_FEN)

        # M1: +250 cp, M2: +150 cp (Delta CP = 100 cp < 150 cp)
        m1 = _make_engine_line(1, 250, None, "g5e6", ["g5e6", "f7e6", "d3g6", "e8e7", "c1f4", "d8a5"])
        m2 = _make_engine_line(2, 150, None, "g5e4", ["g5e4", "f6e4", "d3e4"])

        is_a1 = _evaluate_gate_a1(
            board_before=board,
            played_uci="g5e6",
            m1_line=m1,
            m2_line=m2,
            m3_line=None,
            mover_is_white=True,
            cp_after=250,
            mate_after=None,
        )
        assert is_a1 is False, "Expected False when Delta-CP < 150 cp"

    def test_6_alternative_m3_consistency_guard_fails_gate_a1(self):
        """6. M3 close alternative (Delta-W(1,3) < 15.0%) fails Gate A1 Alternative Consistency Guard."""
        board = chess.Board(AUTHENTIC_CARO_KANN_A1_FEN)

        # M1: +378 cp (80.1%), M2: +120 cp (60.9%, Delta W1,2 = 19.2%), but M3 is +350 cp (78.0%, Delta W1,3 = 2.1% < 15%)
        m1 = _make_engine_line(1, 378, None, "g5e6", ["g5e6", "f7e6", "d3g6", "e8e7", "c1f4", "d8a5"])
        m2 = _make_engine_line(2, 120, None, "g5e4", ["g5e4", "f6e4", "d3e4"])
        m3 = _make_engine_line(3, 350, None, "c1f4", ["c1f4", "f6e4", "d3e4"])

        is_a1 = _evaluate_gate_a1(
            board_before=board,
            played_uci="g5e6",
            m1_line=m1,
            m2_line=m2,
            m3_line=m3,
            mover_is_white=True,
            cp_after=378,
            mate_after=None,
        )
        assert is_a1 is False, "M3 close alternative must trigger Alternative Consistency Guard rejection"

    def test_7_insufficient_material_sacrifice_at_t2_fails_gate_a1(self):
        """7. A move without net material deficit <= -100 cp at T2 fails Gate A1."""
        board = chess.Board(AUTHENTIC_CARO_KANN_A1_FEN)

        # Move that makes quiet developing moves without any capture (Delta M2 = 0)
        m1 = _make_engine_line(1, 300, None, "f1e1", ["f1e1", "f8d6", "b1d2", "e8g8"])
        m2 = _make_engine_line(2, 50, None, "g5e4", ["g5e4", "f6e4"])

        is_a1 = _evaluate_gate_a1(
            board_before=board,
            played_uci="f1e1",
            m1_line=m1,
            m2_line=m2,
            m3_line=None,
            mover_is_white=True,
            cp_after=300,
            mate_after=None,
        )
        assert is_a1 is False, "Quiet move without net sacrifice must fail Gate A1"

    def test_8_garbage_time_exclusion_fails_gate_a1(self):
        """8. Pre-move eval >= 700 cp or Win% >= 98.0% is excluded as garbage time."""
        board = chess.Board(AUTHENTIC_CARO_KANN_A1_FEN)

        m1 = _make_engine_line(1, 800, None, "g5e6", ["g5e6", "f7e6", "d3g6", "e8e7", "c1f4", "d8a5"])
        m2 = _make_engine_line(2, 200, None, "g5e4", ["g5e4", "f6e4"])

        classification = classify_move(
            cp_before=750,  # Crushing pre-move runaway advantage
            cp_after=800,
            played_uci="g5e6",
            best_uci="g5e6",
            is_only_legal_move=False,
            ply_number=30,
            mate_before=None,
            mate_after=None,
            multipv_lines=[m1, m2],
            board_before=board,
        )
        assert classification == "Best", f"Expected 'Best' in garbage time, got '{classification}'"

    def test_9_lost_cause_exclusion_fails_gate_a1(self):
        """9. Post-move eval <= -500 cp or Win% <= 5.0% is excluded as lost cause."""
        board = chess.Board(AUTHENTIC_CARO_KANN_A1_FEN)

        m1 = _make_engine_line(1, -550, None, "g5e6", ["g5e6", "f7e6", "d3g6", "e8e7", "c1f4", "d8a5"])
        m2 = _make_engine_line(2, -900, None, "g5e4", ["g5e4", "f6e4"])

        classification = classify_move(
            cp_before=-600,
            cp_after=-550,
            played_uci="g5e6",
            best_uci="g5e6",
            is_only_legal_move=False,
            ply_number=30,
            mate_before=None,
            mate_after=None,
            multipv_lines=[m1, m2],
            board_before=board,
        )
        assert classification == "Best", f"Expected 'Best' in dead-lost position, got '{classification}'"

    def test_10_missing_or_incomplete_multipv_falls_back_to_best(self):
        """10. Missing MultiPV lines or len < 2 falls back gracefully to 'Best'."""
        board = chess.Board(AUTHENTIC_CARO_KANN_A1_FEN)

        classification = classify_move(
            cp_before=40,
            cp_after=378,
            played_uci="g5e6",
            best_uci="g5e6",
            is_only_legal_move=False,
            ply_number=15,
            mate_before=None,
            mate_after=None,
            multipv_lines=None,  # MultiPV failed
            board_before=board,
        )
        assert classification == "Best", f"Expected 'Best' on missing MultiPV, got '{classification}'"

    def test_11_white_black_perspective_parity(self):
        """11. Black mover sound positional sacrifice is handled identically -> 'Brilliant'."""
        board = chess.Board(AUTHENTIC_CARO_KANN_A1_MIRROR_BLACK_FEN)
        assert board.turn == chess.BLACK

        # Black plays 8...Nxe3! (g4e3)
        # White eval is -378 cp -> Black mover eval is +378 cp
        m1 = _make_engine_line(1, -378, None, "g4e3", ["g4e3", "f2e3", "d6g3", "e1e2", "c8f5", "d8a5"])
        m2 = _make_engine_line(2, -120, None, "g4e5", ["g4e5", "f3e5", "d6e5"])
        m3 = _make_engine_line(3, -9, None, "g4h6", ["g4h6", "f1d3"])

        classification = classify_move(
            cp_before=40,
            cp_after=378,
            played_uci="g4e3",
            best_uci="g4e3",
            is_only_legal_move=False,
            ply_number=16,
            mate_before=None,
            mate_after=None,
            multipv_lines=[m1, m2, m3],
            board_before=board,
        )
        assert classification == "Brilliant", f"Expected 'Brilliant' for Black sound sacrifice, got '{classification}'"

    def test_12_gate_a2_behavior_remains_unchanged(self):
        """12. Sound tactical Queen sacrifice (Qb8+) qualifies as 'Brilliant'."""
        board = chess.Board(AUTHENTIC_OPERA_FEN)

        m1 = _make_engine_line(1, None, 2, "b3b8", ["b3b8", "d7b8", "d1d8"])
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

    def test_13_existing_inferior_move_classifications_remain_unchanged(self):
        """13. Inferior moves retain their existing non-best classifications."""
        fen = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
        board = chess.Board(fen)

        classification = classify_move(
            cp_before=25,
            cp_after=-80,
            played_uci="f3g1",
            best_uci="f1c4",
            is_only_legal_move=False,
            ply_number=5,
            mate_before=None,
            mate_after=None,
            board_before=board,
        )
        assert classification in ("Inaccuracy", "Mistake"), f"Expected Inaccuracy/Mistake, got '{classification}'"

    def test_14_prefilter_rejects_non_candidates_early(self):
        """14. Fast pre-filter rejects non-candidates without triggering MultiPV."""
        board = chess.Board(AUTHENTIC_CARO_KANN_A1_FEN)

        # Truncated PV (< 4 plies) without mate
        m_short = _make_engine_line(1, 200, None, "g5e6", ["g5e6", "f7e6"])
        assert _is_gate_a1_candidate(board, "g5e6", m_short, 40, None) is False

        # Routine non-sacrificial move
        m_quiet = _make_engine_line(1, 50, None, "c1e3", ["c1e3", "f8d6", "b1d2", "e8g8"])
        assert _is_gate_a1_candidate(board, "c1e3", m_quiet, 40, None) is False


class TestGateA1RealEngineIntegration:
    """Real Stockfish 19 live integration tests."""

    @pytest.fixture(autouse=True)
    def setup_app_and_engine(self, app):
        """Ensure Flask app context and Stockfish engine configuration are loaded."""
        self.app = app
        yield

    def test_15_real_stockfish_caro_kann_piece_sacrifice_qualifies(self):
        """15. Real Stockfish 19 analysis on Caro-Kann 8. Nxe6 computes cp_before from engine -> 'Brilliant'."""
        board = chess.Board(AUTHENTIC_CARO_KANN_A1_FEN)
        assert board.is_valid() is True
        played_move = "g5e6"
        assert chess.Move.from_uci(played_move) in board.legal_moves

        # Execute live MultiPV-3 depth-limited analysis (depth 16, no wall-clock cutoff)
        engine = chess.engine.SimpleEngine.popen_uci(self.app.config["STOCKFISH_PATH"])
        try:
            engine.configure({
                "Threads": self.app.config["STOCKFISH_THREADS"],
                "Hash": self.app.config["STOCKFISH_HASH_MB"],
            })
            infos = engine.analyse(board, chess.engine.Limit(depth=16), multipv=3)
            if isinstance(infos, dict):
                infos = [infos]
            lines = [
                EngineService._info_to_line(board, info, rank)
                for rank, info in enumerate(infos, start=1)
            ]
        finally:
            engine.quit()
        assert len(lines) >= 2
        m1 = lines[0]

        # Engine confirms 8. Nxe6 is the top choice
        assert m1.best_move_uci == played_move
        assert m1.eval_cp is not None and m1.eval_cp >= 200

        # Compute before-eval honestly from the real engine top line in mover's perspective
        mover_is_white = (board.turn == chess.WHITE)
        cp_before = _signed_cp_for_side(m1.eval_cp, m1.eval_mate, mover_is_white)
        mate_before = m1.eval_mate if mover_is_white else (-m1.eval_mate if m1.eval_mate is not None else None)

        # Pre-filter check
        is_candidate = _is_gate_a1_candidate(board, played_move, m1, cp_before, mate_before)
        assert is_candidate is True, "Authentic Caro-Kann sacrifice must pass Gate A1 pre-filter"

        # Classification check (win% before < 90%, sound sacrifice -> Brilliant)
        classification = classify_move(
            cp_before=cp_before,
            cp_after=cp_before,
            played_uci=played_move,
            best_uci=m1.best_move_uci,
            is_only_legal_move=False,
            ply_number=15,
            mate_before=mate_before,
            mate_after=mate_before,
            multipv_lines=lines,
            board_before=board,
        )
        assert classification == "Brilliant", f"Expected 'Brilliant' on live Stockfish 19, got '{classification}'"
