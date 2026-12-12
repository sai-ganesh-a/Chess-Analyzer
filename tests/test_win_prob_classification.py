"""
Unit and regression tests for Win-Probability-Based Move Classification (Phase 9 - Stage 2C-4).
"""

import pytest
from app.services.analysis_service import classify_move
from app.services.accuracy_service import win_percent, calculate_move_accuracy


class TestWinProbClassification:
    """Test suite for calibrated win-probability-based move classification."""

    def test_scenario_plus_10_to_plus_8_is_good(self):
        # +10.00 -> +8.00 (dW = 2.54% <= EXCELLENT_MAX_WIN_LOSS 3.0%) -> Excellent (not Mistake)
        res = classify_move(1000, 800, "a2a3", "e2e4", False, 15)
        assert res == "Excellent"

    def test_scenario_plus_8_to_plus_5_is_inaccuracy(self):
        # +8.00 -> +5.00 (dW = 8.70%) -> Inaccuracy (not Blunder)
        res = classify_move(800, 500, "a2a3", "e2e4", False, 15)
        assert res == "Inaccuracy"

    def test_scenario_plus_3_to_plus_1_is_mistake(self):
        # +3.00 -> +1.00 (dW = 16.01%, after is +1.00 which is not drawn) -> Mistake
        res = classify_move(300, 100, "a2a3", "e2e4", False, 15)
        assert res == "Mistake"

    def test_scenario_plus_3_to_zero_is_missed_win(self):
        # +3.00 -> 0.00 (dW = 25.11%) after opponent error -> Miss
        res = classify_move(300, 0, "a2a3", "e2e4", False, 15, prev_opp_delta_w=15.0)
        assert res == "Miss"

    def test_scenario_plus_1_to_minus_1_is_mistake(self):
        # +1.00 -> -1.00 (dW = 18.21%) -> Mistake
        res = classify_move(100, -100, "a2a3", "e2e4", False, 15)
        assert res == "Mistake"

    def test_scenario_plus_050_to_minus_050_is_inaccuracy(self):
        # +0.50 -> -0.50 (dW = 9.18%) -> Inaccuracy
        res = classify_move(50, -50, "a2a3", "e2e4", False, 15)
        assert res == "Inaccuracy"

    def test_scenario_minus_5_to_minus_2_non_best_is_excellent(self):
        # -5.00 -> -2.00 (dW = 0.0%), non-best move -> Excellent (not Best)
        res = classify_move(-500, -200, "a2a3", "e2e4", False, 15)
        assert res == "Excellent"

    def test_scenario_minus_350_to_zero_non_best_is_good(self):
        # -3.50 -> 0.00, non-best defensive save into draw improves win% -> Excellent
        res = classify_move(-350, 0, "a2a3", "e2e4", False, 15)
        assert res == "Excellent"

    def test_scenario_minus_8_to_minus_11_not_blunder(self):
        # -8.00 -> -11.00 (dW = 3.28%) in dead lost position -> Good (not Blunder)
        res = classify_move(-800, -1100, "a2a3", "e2e4", False, 15)
        assert res in ("Good", "Inaccuracy")
        assert res != "Blunder"

    def test_scenario_mate_win_to_loss_is_blunder(self):
        # +M2 -> -M1 -> Blunder
        res = classify_move(2980, -2990, "a2a3", "e2e4", False, 15, mate_before=2, mate_after=-1)
        assert res == "Blunder"

    def test_scenario_mate_to_crushing_cp_is_good(self):
        # +M2 -> +10.00 (lost forced mate while keeping win% >= 60%) -> Miss
        res = classify_move(2980, 1000, "a2a3", "e2e4", False, 15, mate_before=2, mate_after=None)
        assert res == "Miss"

    def test_forced_move_precedence(self):
        # Forced move returns Forced Move regardless of eval drop
        res = classify_move(500, -500, "a2a3", "e2e4", is_only_legal_move=True, ply_number=15)
        assert res == "Forced Move"

    def test_terminal_checkmate_delivered_is_best(self):
        # Delivering checkmate returns Best
        res = classify_move(100, 3000, "a2a3", "e2e4", False, 15, mate_after=0)
        assert res == "Best"

    def test_terminal_stalemate_handling(self):
        # Stalemate from winning position (+300 to stalemate) after opponent error is Miss
        res_win = classify_move(300, 0, "a2a3", "e2e4", False, 15, is_stalemate=True, prev_opp_delta_w=15.0)
        assert res_win == "Miss"
        # Stalemate from losing position (-350 to stalemate) improves win% -> Excellent
        res_def = classify_move(-350, 0, "a2a3", "e2e4", False, 15, is_stalemate=True)
        assert res_def == "Excellent"

    def test_white_and_black_symmetry(self):
        # White move: +10.00 -> +8.00 (dW = 2.54% <= 3.0% -> Excellent)
        res_w = classify_move(1000, 800, "a2a3", "e2e4", False, 15)
        # Black move: Black was +10.00, now +8.00 from Black's perspective
        res_b = classify_move(1000, 800, "a7a6", "e7e5", False, 16)
        assert res_w == res_b == "Excellent"

        # White move: +0.50 -> -0.50
        res_w_swing = classify_move(50, -50, "a2a3", "e2e4", False, 15)
        # Black move: Black was +0.50, now -0.50 from Black's perspective
        res_b_swing = classify_move(50, -50, "a7a6", "e7e5", False, 16)
        assert res_w_swing == res_b_swing == "Inaccuracy"

    def test_delta_w_boundaries(self):
        # 1. Excellent / Good boundary at 2.0%
        # At cp_before = 0: W(0) = 50.0%
        # W - 1.9% = 48.1% -> cp approx -7.6 cp
        # W - 2.1% = 47.9% -> cp approx -8.4 cp
        # Let's test with exact cp giving dW around 2.0%:
        # dW <= 2.0 -> Excellent; dW > 2.0 -> Good
        # For cp_before=100 (W=59.10%), cp_after=90 (W=58.20%, dW=0.90% <= 2.0%) -> Excellent
        assert classify_move(100, 90, "a2a3", "e2e4", False, 15) == "Excellent"
        # For cp_before=100, cp_after=65 (W=55.95%, dW=3.15% in (2, 6]) -> Good
        assert classify_move(100, 65, "a2a3", "e2e4", False, 15) == "Good"
        # For cp_before=100, cp_after=0 (W=50.0%, dW=9.10% in (6, 12]) -> Inaccuracy
        assert classify_move(100, 0, "a2a3", "e2e4", False, 15) == "Inaccuracy"
        # For cp_before=100, cp_after=-100 (W=40.90%, dW=18.21% in (12, 25]) -> Mistake
        assert classify_move(100, -100, "a2a3", "e2e4", False, 15) == "Mistake"
        # For cp_before=100, cp_after=-300 (W=24.89%, dW=34.21% > 25) -> Blunder
        assert classify_move(100, -300, "a2a3", "e2e4", False, 15) == "Blunder"

    def test_improving_non_best_never_receives_best(self):
        # Even when eval improves from -200 to +100, non-best receives Excellent, not Best
        res = classify_move(-200, 100, "a2a3", "e2e4", False, 15)
        assert res == "Excellent"
        assert res != "Best"

    def test_engine_best_move_with_large_swing_is_best(self):
        # Engine-best move with a 150cp+ swing is Best when no independent Great Move evidence exists
        assert classify_move(100, 260, "d1h5", "d1h5", False, 15) == "Best"

    def test_engine_best_move_with_small_swing_is_best(self):
        # Engine-best move with a small swing is Best
        assert classify_move(50, 50, "e2e4", "e2e4", False, 15) == "Best"
        assert classify_move(50, 60, "e2e4", "e2e4", False, 15) == "Best"

    def test_non_best_moves_cannot_receive_great_move(self):
        # Non-best moves, regardless of evaluation swing, can never receive Great Move
        assert classify_move(0, 300, "a2a3", "e2e4", False, 15) != "Great Move"
        assert classify_move(100, 260, "a2a3", "e2e4", False, 15) != "Great Move"

    def test_great_move_classification_string_supported(self):
        # "Great Move" remains a supported classification across the performance metrics and AI services
        from app.services.ai_commentary_service import POSITIVE_CLASSIFICATIONS
        assert "Great Move" in POSITIVE_CLASSIFICATIONS

    def test_cleaned_rule4a_mate_maintenance_and_rule2_checkmate(self):
        # Rule 2: terminal checkmate delivered always yields "Best"
        assert classify_move(0, 0, "a2a3", "e2e4", False, 15, mate_before=3, mate_after=0) == "Best"
        assert classify_move(0, 0, "a2a3", "e2e4", False, 15, mate_before=None, mate_after=0) == "Best"
        # Rule 4a: mate maintenance (mate_before > 0, mate_after > 0)
        assert classify_move(0, 0, "a2a3", "e2e4", False, 15, mate_before=3, mate_after=2) == "Best"
        assert classify_move(0, 0, "a2a3", "e2e4", False, 15, mate_before=3, mate_after=4) == "Good"
        assert classify_move(0, 0, "a2a3", "e2e4", False, 15, mate_before=2, mate_after=6) == "Inaccuracy"

    def test_cleaned_rule7_defensive_save_to_draw(self):
        # Rule 3 catches engine-best move first
        assert classify_move(-500, 0, "e2e4", "e2e4", False, 15) == "Best"
        # Non-best defensive save into draw improves win% -> Excellent
        assert classify_move(-500, 0, "a2a3", "e2e4", False, 15) == "Excellent"
        assert classify_move(-500, 0, "a2a3", "e2e4", False, 15, is_stalemate=True) == "Excellent"
