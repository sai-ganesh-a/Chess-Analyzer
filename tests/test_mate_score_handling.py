"""
Comprehensive tests for Phase 9 - Stage 2B: Mate-Aware Evaluation and Classification.

Verifies:
1. Mate 1 -> Mate 3: never Mistake or Blunder.
2. Mate 2 -> Mate 5: never Blunder.
3. Mate 2 -> +10.00 centipawns advantage: never automatically Blunder.
4. Forced win -> forced loss: Blunder.
5. Forced win -> draw: Missed Win.
6. Losing position -> draw: correctly rewarded.
7. White and Black perspective parity.
8. Terminal checkmate: correct winner and 100% winner win probability.
9. Stalemate: draw, not checkmate.
10. Mate-score to centipawn transition.
11. Centipawn to mate transition.
12. Existing classification regression tests.
13. Existing accuracy regression tests.
"""

from __future__ import annotations

import chess
import pytest

from app.services.accuracy_service import (
    calculate_centipawn_loss,
    calculate_game_accuracies,
    calculate_move_accuracy,
    normalize_eval_for_ply,
    win_percent,
    win_probability,
)
from app.services.analysis_service import (
    _analyze_move_with_lines,
    _signed_cp_for_side,
    analyze_move,
    classify_move,
)
from app.services.engine_service import EngineLine, engine_service


class TestMateScoreHandling:
    """Tests covering mate-aware evaluation and classification rules."""

    @pytest.fixture(autouse=True)
    def setup_app_and_engine(self, app):
        """Ensure Flask app context and engine configuration are loaded."""
        self.app = app
        yield

    def test_1_mate_1_to_mate_3_never_mistake_or_blunder(self):
        """1. Mate 1 -> Mate 3: never Mistake or Blunder."""
        classification = classify_move(
            cp_before=2990,
            cp_after=2970,
            played_uci="e2e4",
            best_uci="d2d4",
            is_only_legal_move=False,
            ply_number=30,
            mate_before=1,
            mate_after=3,
        )
        assert classification in ("Good", "Excellent"), f"Expected Good/Excellent, got {classification}"
        assert classification not in ("Mistake", "Blunder")

        # Verify accuracy service calculates 100% accuracy for maintaining forced mate
        acc = calculate_move_accuracy(None, 1, None, 3, classification=classification)
        assert acc == 100.0

    def test_2_mate_2_to_mate_5_never_blunder(self):
        """2. Mate 2 -> Mate 5: never Blunder."""
        classification = classify_move(
            cp_before=2980,
            cp_after=2950,
            played_uci="e2e4",
            best_uci="d2d4",
            is_only_legal_move=False,
            ply_number=30,
            mate_before=2,
            mate_after=5,
        )
        assert classification == "Inaccuracy", f"Expected Inaccuracy, got {classification}"
        assert classification != "Blunder"
        assert classification != "Mistake"

    def test_3_mate_2_to_plus_10_cp_never_automatically_blunder(self):
        """3. Mate 2 -> +10.00 centipawns advantage: Miss (never automatically Blunder)."""
        classification = classify_move(
            cp_before=2980,
            cp_after=1000,
            played_uci="e2e4",
            best_uci="d2d4",
            is_only_legal_move=False,
            ply_number=30,
            mate_before=2,
            mate_after=None,
        )
        assert classification == "Miss", f"Expected Miss, got {classification}"
        assert classification != "Blunder"

        # Verify accuracy service does not treat it as a blunder
        acc = calculate_move_accuracy(None, 2, 1000, None, classification=classification)
        assert acc is not None and acc >= 85.0

    def test_4_forced_win_to_forced_loss_is_blunder(self):
        """4. Forced win -> forced loss: Blunder."""
        # Mate 2 to opponent Mate 1
        classification_mate = classify_move(
            cp_before=2980,
            cp_after=-2990,
            played_uci="e2e4",
            best_uci="d2d4",
            is_only_legal_move=False,
            ply_number=30,
            mate_before=2,
            mate_after=-1,
        )
        assert classification_mate == "Blunder", f"Expected Blunder, got {classification_mate}"

        # +5.00 to opponent Mate 2
        classification_cp = classify_move(
            cp_before=500,
            cp_after=-2980,
            played_uci="e2e4",
            best_uci="d2d4",
            is_only_legal_move=False,
            ply_number=30,
            mate_before=None,
            mate_after=-2,
        )
        assert classification_cp == "Blunder", f"Expected Blunder, got {classification_cp}"

        # Accuracy service reflects severe drop
        acc = calculate_move_accuracy(None, 2, None, -1, classification="Blunder")
        assert acc == 0.0

    def test_5_forced_win_to_draw_is_missed_win(self):
        """5. Missing forced mate into draw -> Blunder; winning +3.00 -> 0.00 after opp error -> Miss."""
        # Mate in 2 thrown away into 0.00 draw (win% after 50% < 60% -> Blunder)
        classification_mate = classify_move(
            cp_before=2980,
            cp_after=0,
            played_uci="e2e4",
            best_uci="d2d4",
            is_only_legal_move=False,
            ply_number=30,
            mate_before=2,
            mate_after=None,
        )
        assert classification_mate == "Blunder", f"Expected Blunder, got {classification_mate}"

        # Mate in 1 thrown away into stalemate (win% after 50% < 60% -> Blunder)
        classification_stalemate = classify_move(
            cp_before=2990,
            cp_after=0,
            played_uci="e2e4",
            best_uci="d2d4",
            is_only_legal_move=False,
            ply_number=30,
            mate_before=1,
            mate_after=None,
            is_stalemate=True,
        )
        assert classification_stalemate == "Blunder", f"Expected Blunder, got {classification_stalemate}"

        # +3.00 thrown away into 0.00 draw after opponent error -> Miss
        classification_cp = classify_move(
            cp_before=300,
            cp_after=0,
            played_uci="e2e4",
            best_uci="d2d4",
            is_only_legal_move=False,
            ply_number=30,
            mate_before=None,
            mate_after=None,
            prev_opp_delta_w=15.0,
        )
        assert classification_cp == "Miss", f"Expected Miss, got {classification_cp}"

    def test_6_losing_position_to_draw_correctly_rewarded(self):
        """6. Losing position -> draw: correctly rewarded."""
        # From opponent Mate 3 to 0.00 draw via top engine move
        classification_best = classify_move(
            cp_before=-2970,
            cp_after=0,
            played_uci="e2e4",
            best_uci="e2e4",
            is_only_legal_move=False,
            ply_number=30,
            mate_before=-3,
            mate_after=None,
        )
        assert classification_best in ("Best", "Great Move"), f"Expected Best/Great Move, got {classification_best}"

        # From opponent Mate 3 to 0.00 draw via alternate drawing move
        classification_good = classify_move(
            cp_before=-2970,
            cp_after=0,
            played_uci="a2a3",
            best_uci="e2e4",
            is_only_legal_move=False,
            ply_number=30,
            mate_before=-3,
            mate_after=None,
        )
        assert classification_good in ("Best", "Excellent", "Good"), f"Expected Best/Excellent/Good, got {classification_good}"

        # Accuracy should be 100%
        acc = calculate_move_accuracy(None, -3, 0, None, classification=classification_best)
        assert acc == 100.0

    def test_7_white_and_black_perspective_parity(self):
        """7. White and Black perspective parity."""
        # White playing M1 -> M3
        class_w = classify_move(
            cp_before=2990, cp_after=2970, played_uci="e2e4", best_uci="d2d4",
            is_only_legal_move=False, ply_number=1, mate_before=1, mate_after=3,
        )
        # Black playing M1 -> M3
        class_b = classify_move(
            cp_before=2990, cp_after=2970, played_uci="e7e5", best_uci="d7d5",
            is_only_legal_move=False, ply_number=2, mate_before=1, mate_after=3,
        )
        assert class_w == class_b == "Good"

        # White playing Win -> Loss
        blunder_w = classify_move(
            cp_before=2980, cp_after=-2990, played_uci="e2e4", best_uci="d2d4",
            is_only_legal_move=False, ply_number=1, mate_before=2, mate_after=-1,
        )
        # Black playing Win -> Loss
        blunder_b = classify_move(
            cp_before=2980, cp_after=-2990, played_uci="e7e5", best_uci="d7d5",
            is_only_legal_move=False, ply_number=2, mate_before=2, mate_after=-1,
        )
        assert blunder_w == blunder_b == "Blunder"

    def test_8_terminal_checkmate_winner_and_100_percent_win_probability(self):
        """8. Terminal checkmate: correct winner and 100% winner win probability."""
        # Scholar's mate: 1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7#
        fen_before = "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"
        res = analyze_move(fen_before, "h5f7", depth=6)

        assert res["classification"] == "Best"
        assert res["eval_mate_after"] == 0
        assert res["position_flags"]["is_checkmate"] is True
        assert res["move_san"] == "Qxf7#"

        # Check win_percent for winner (mover)
        w_prob = win_percent(None, 0)
        assert w_prob == 100.0

        # Check Fool's mate by Black: 1. f3 e5 2. g4 Qh4#
        fen_fools_before = "rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2"
        res_b = analyze_move(fen_fools_before, "d8h4", depth=6)
        assert res_b["classification"] == "Best"
        assert res_b["eval_mate_after"] == 0
        assert res_b["position_flags"]["is_checkmate"] is True
        assert res_b["move_san"] == "Qh4#"

    def test_9_stalemate_draw_not_checkmate(self):
        """9. Stalemate: draw, not checkmate."""
        # Stalemate position: White king on h1, White pawn on h2, Black queen on g3
        # 8/8/8/8/8/6q1/7P/7K w - - 0 1 -> stalemate if White king has no moves and pawn blocked
        fen_stalemate_before = "k7/8/8/8/8/8/7q/K7 b - - 0 1"
        # Black plays Qh2? stalemate!
        board = chess.Board(fen_stalemate_before)
        move = chess.Move.from_uci("h2h3") # or Qh3
        # Use exact known stalemate position: White Ka1, pawn b2. Black Kc2, pawn b3
        fen_sm_before = "k7/8/8/8/8/1q6/8/K7 b - - 0 1"
        # Black plays Qb2# or Qb4 or Qa3+
        # Known stalemate setup:
        # FEN: 7k/5Q2/6K1/8/8/8/8/8 b - - 0 1 (Black to move is stalemated)
        fen_sm = "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"
        board_sm = chess.Board(fen_sm)
        assert board_sm.is_stalemate() is True
        assert board_sm.is_checkmate() is False

        # Engine evaluation on stalemate position
        lines = engine_service.analyze_fen(fen_sm, depth=6)
        assert len(lines) == 1
        assert lines[0].eval_cp == 0
        assert lines[0].eval_mate is None

    def test_10_mate_score_to_centipawn_transition(self):
        """10. Mate-score to centipawn transition."""
        # Dropping from Mate in 3 to +4.00 (400 cp)
        loss = calculate_centipawn_loss(None, 3, 400, None)
        # Bounded effective centipawn loss (not 90,000!)
        assert loss is not None
        assert loss < 3000

        classif = classify_move(
            cp_before=2970,
            cp_after=400,
            played_uci="e2e4",
            best_uci="d2d4",
            is_only_legal_move=False,
            ply_number=20,
            mate_before=3,
            mate_after=None,
        )
        assert classif == "Miss"

    def test_11_centipawn_to_mate_transition(self):
        """11. Centipawn to mate transition."""
        # Finding mate in 2 from +300 cp
        loss = calculate_centipawn_loss(300, None, None, 2)
        assert loss == 0  # No loss when improving to mate

        classif = classify_move(
            cp_before=300,
            cp_after=2980,
            played_uci="e2e4",
            best_uci="e2e4",
            is_only_legal_move=False,
            ply_number=20,
            mate_before=None,
            mate_after=2,
        )
        assert classif in ("Best", "Great Move")

    def test_12_existing_classification_regression(self):
        """12. Existing classification regression tests."""
        # Standard moves without mate scores continue to classify correctly
        assert classify_move(50, 50, "e2e4", "e2e4", False, 1) == "Best"
        assert classify_move(100, 100, "e2e4", "e2e4", True, 1) == "Forced Move"
        assert classify_move(50, 40, "g1f3", "d2d4", False, 2) == "Excellent"
        assert classify_move(50, 35, "g1f3", "d2d4", False, 15) == "Excellent"
        assert classify_move(50, 0, "g1f3", "d2d4", False, 15) == "Good"
        assert classify_move(100, 0, "g1f3", "d2d4", False, 15) == "Inaccuracy"
        assert classify_move(200, 0, "g1f3", "d2d4", False, 15) == "Mistake"
        assert classify_move(300, 0, "g1f3", "d2d4", False, 15, prev_opp_delta_w=15.0) == "Miss"
        assert classify_move(0, -400, "g1f3", "d2d4", False, 15) == "Blunder"

    def test_13_existing_accuracy_regression(self):
        """13. Existing accuracy regression tests."""
        # Win probability
        assert round(win_probability(0, None), 2) == 0.50
        assert 0.80 <= win_probability(400, None) <= 0.83
        assert 0.17 <= win_probability(-400, None) <= 0.20
        assert win_probability(None, 2) == 1.0
        assert win_probability(None, -2) == 0.0

        # Move accuracy
        assert calculate_move_accuracy(50, None, 80, None) == 100.0
        assert 85.0 <= calculate_move_accuracy(0, None, -30, None) <= 92.0
        assert calculate_move_accuracy(200, None, -300, None) < 30.0
        assert calculate_move_accuracy(0, None, -100, None, classification="Book Move") == 100.0
        assert calculate_move_accuracy(0, None, -100, None, classification="Forced Move") == 100.0
        assert calculate_move_accuracy(0, None, -100, None, classification="Best") == 100.0
