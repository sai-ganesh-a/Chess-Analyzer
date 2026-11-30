"""Unit tests for the AccuracyService."""

import math
import pytest
from app.services.accuracy_service import (
    MAX_CPL_PER_MOVE,
    WIN_PROB_K,
    win_percent,
    win_probability,
    calculate_move_accuracy,
    calculate_centipawn_loss,
    normalize_eval_for_ply,
    calculate_game_accuracies,
)


class TestAccuracyService:
    def test_win_probability_equal_position(self):
        prob = win_probability(0, None)
        assert round(prob, 2) == 0.50
        assert round(win_percent(0, None), 1) == 50.0

    def test_win_probability_large_advantage(self):
        prob = win_probability(400, None)
        assert 0.80 <= prob <= 0.83
        assert 80.0 <= win_percent(400, None) <= 83.0

    def test_win_probability_large_disadvantage(self):
        prob = win_probability(-400, None)
        assert 0.17 <= prob <= 0.20
        assert 17.0 <= win_percent(-400, None) <= 20.0

    def test_win_probability_mate(self):
        assert win_probability(None, 2) == 1.0
        assert win_probability(None, -2) == 0.0
        assert win_percent(None, 2) == 100.0
        assert win_percent(None, -2) == 0.0

    def test_move_accuracy_perfect_move(self):
        # Best move: eval maintained or improved
        acc = calculate_move_accuracy(50, None, 80, None)
        assert acc == 100.0

    def test_move_accuracy_minor_inaccuracy(self):
        # 30 cp loss from equal position
        acc = calculate_move_accuracy(0, None, -30, None)
        assert 85.0 <= acc <= 92.0

    def test_move_accuracy_blunder(self):
        # Blunder: from +200 to -300
        acc = calculate_move_accuracy(200, None, -300, None)
        assert acc < 30.0

    def test_move_accuracy_book_and_forced_moves(self):
        assert calculate_move_accuracy(0, None, -100, None, classification="Book Move") == 100.0
        assert calculate_move_accuracy(0, None, -100, None, classification="Forced Move") == 100.0
        assert calculate_move_accuracy(0, None, -100, None, classification="Best") == 100.0
        assert calculate_move_accuracy(0, None, -100, None, classification="Great Move") == 100.0

    def test_move_accuracy_missing_evals(self):
        assert calculate_move_accuracy(None, None, None, None) is None
        assert calculate_move_accuracy(0, None, None, None) is None

    def test_centipawn_loss_calculation(self):
        assert calculate_centipawn_loss(100, None, 40, None) == 60
        assert calculate_centipawn_loss(50, None, 90, None) == 0  # No negative loss

    def test_centipawn_loss_mate_transition(self):
        # Losing forced mate (+M2 to -M1)
        loss = calculate_centipawn_loss(None, 2, None, -1)
        assert loss is not None and loss > 5000

    def test_normalize_eval_for_ply(self):
        # White move (ply 1, 3, etc): unchanged
        cp, mate = normalize_eval_for_ply(150, None, is_white_move=True)
        assert cp == 150
        # Black move (ply 2, 4, etc): flipped
        cp, mate = normalize_eval_for_ply(150, None, is_white_move=False)
        assert cp == -150

        # Mate scores flipped for black
        cp, mate = normalize_eval_for_ply(None, 3, is_white_move=False)
        assert mate == -3

    def test_calculate_game_accuracies(self):
        moves = [
            {"ply_number": 1, "eval_cp": 20, "eval_cp_before": 0, "classification": "Book Move"},
            {"ply_number": 2, "eval_cp": 10, "eval_cp_before": 20, "classification": "Best"},
            {"ply_number": 3, "eval_cp": -200, "eval_cp_before": 10, "classification": "Blunder"},
            {"ply_number": 4, "eval_cp": -210, "eval_cp_before": -200, "classification": "Best"},
        ]
        result = calculate_game_accuracies(moves)
        assert "white" in result and "black" in result
        assert result["white"]["moves_analyzed"] == 1  # Book Move excluded
        assert result["black"]["moves_analyzed"] == 2
        assert result["white"]["accuracy"] is not None
        assert result["black"]["accuracy"] is not None
        # Black played 2 best moves so accuracy should be much higher than White who blundered
        assert result["black"]["accuracy"] > result["white"]["accuracy"]
        assert result["white"]["accuracy"] <= 75.0

    def test_acpl_capping_constant_value(self):
        assert MAX_CPL_PER_MOVE == 1000

    def test_acpl_normal_values_below_cap_unchanged(self):
        # Moves with normal CPL (e.g. 20, 40, 60): average is exactly (20+40+60)/3 = 40.0
        moves = [
            {"ply_number": 1, "eval_cp_before": 100, "eval_cp": 80, "classification": "Good"},
            {"ply_number": 3, "eval_cp_before": 80, "eval_cp": 40, "classification": "Inaccuracy"},
            {"ply_number": 5, "eval_cp_before": 40, "eval_cp": -20, "classification": "Inaccuracy"},
        ]
        res = calculate_game_accuracies(moves)
        assert res["white"]["acpl"] == 40.0

    def test_acpl_above_1000_contributes_exactly_1000(self):
        # Single move with 1500 CPL (from +2000 to +500)
        moves = [
            {"ply_number": 1, "eval_cp_before": 2000, "eval_cp": 500, "classification": "Blunder"}
        ]
        # Raw CPL is 1500
        raw_cpl = calculate_centipawn_loss(2000, None, 500, None)
        assert raw_cpl == 1500
        # In ACPL aggregation, it is capped at MAX_CPL_PER_MOVE (1000)
        res = calculate_game_accuracies(moves)
        assert res["white"]["acpl"] == 1000.0

    def test_acpl_mate_transition_contributes_max_1000(self):
        # Single move blundering mate (+M2 to -M1)
        moves = [
            {"ply_number": 1, "eval_cp_before": None, "eval_mate_before": 2, "eval_cp": None, "eval_mate": -1, "classification": "Blunder"}
        ]
        # Raw CPL is 5,970 (preserved)
        raw_cpl = calculate_centipawn_loss(None, 2, None, -1)
        assert raw_cpl == 5970
        # In ACPL aggregation, capped at 1000.0
        res = calculate_game_accuracies(moves)
        assert res["white"]["acpl"] == 1000.0

    def test_acpl_30_move_game_mate_blunder_expected_43(self):
        # 30-move game for White: 29 moves at 10 CPL, 1 move at 5,970 CPL
        moves = []
        for i in range(1, 30):
            moves.append({
                "ply_number": 2 * i - 1,
                "eval_cp_before": 100,
                "eval_cp": 90,
                "classification": "Good",
            })
        moves.append({
            "ply_number": 59,
            "eval_cp_before": None,
            "eval_mate_before": 2,
            "eval_cp": None,
            "eval_mate": -1,
            "classification": "Blunder",
        })
        res = calculate_game_accuracies(moves)
        # Expected ACPL: (29 * 10 + 1000) / 30 = 1290 / 30 = 43.0
        assert res["white"]["moves_analyzed"] == 30
        assert res["white"]["acpl"] == 43.0

    def test_acpl_white_and_black_symmetry(self):
        # White sequence: 29 moves at 10 CPL, 1 move at 5,970 CPL
        moves_w = []
        for i in range(1, 30):
            moves_w.append({
                "ply_number": 2 * i - 1,
                "eval_cp_before": 100,
                "eval_cp": 90,
                "classification": "Good",
            })
        moves_w.append({
            "ply_number": 59,
            "eval_cp_before": None,
            "eval_mate_before": 2,
            "eval_cp": None,
            "eval_mate": -1,
            "classification": "Blunder",
        })

        # Black sequence: identical transitions from Black's perspective
        moves_b = []
        for i in range(1, 30):
            moves_b.append({
                "ply_number": 2 * i,
                "eval_cp_before": -100,
                "eval_cp": -90,
                "classification": "Good",
            })
        moves_b.append({
            "ply_number": 60,
            "eval_cp_before": None,
            "eval_mate_before": -2,
            "eval_cp": None,
            "eval_mate": 1,
            "classification": "Blunder",
        })

        res_w = calculate_game_accuracies(moves_w)
        res_b = calculate_game_accuracies(moves_b)
        assert res_w["white"]["acpl"] == 43.0
        assert res_b["black"]["acpl"] == 43.0
        assert res_w["white"]["acpl"] == res_b["black"]["acpl"]

    def test_acpl_empty_and_missing_evaluations(self):
        # Empty moves
        res_empty = calculate_game_accuracies([])
        assert res_empty["white"]["acpl"] is None
        assert res_empty["black"]["acpl"] is None
        assert res_empty["white"]["moves_analyzed"] == 0
        assert res_empty["black"]["moves_analyzed"] == 0

        # Moves with None evals
        moves_none = [
            {"ply_number": 1, "eval_cp": None, "eval_mate": None, "classification": "Unclassified"},
            {"ply_number": 2, "eval_cp": None, "eval_mate": None, "classification": "Unclassified"},
        ]
        res_none = calculate_game_accuracies(moves_none)
        assert res_none["white"]["acpl"] is None
        assert res_none["black"]["acpl"] is None

    # --- Stage 3B-1: Regression & Mathematical Hardening Tests ---

    def test_win_percent_special_and_extreme_cases(self):
        assert win_percent(0, None) == 50.0
        assert win_percent(None, 0) == 100.0
        assert win_percent(None, 1) == 100.0
        assert win_percent(None, -1) == 0.0
        assert win_percent(500, None, is_terminal_loss=True) == 0.0
        assert win_percent(None, 2, is_terminal_loss=True) == 0.0
        assert win_percent(20000, None) == 100.0
        assert win_percent(-20000, None) == 0.0
        assert win_percent(float("inf"), None) == 100.0
        assert win_percent(float("-inf"), None) == 0.0
        assert win_percent(float("nan"), None) == 50.0

    def test_move_accuracy_nan_returns_none(self):
        assert calculate_move_accuracy(float("nan"), None, 0, None) is None
        assert calculate_move_accuracy(0, None, float("nan"), None) is None
        assert calculate_move_accuracy(float("nan"), None, float("nan"), None) is None

    def test_move_accuracy_exact_delta_w_values(self):
        # Independent calculation: acc = round(103.1668 * exp(-0.04354 * dw) - 3.1669, 1)
        expected_by_dw = {
            0: 100.0,
            2: 91.4,
            5: 79.8,
            6: 76.3,
            10: 63.6,
            12: 58.0,
            20: 40.0,
            25: 31.6,
        }
        for dw, expected in expected_by_dw.items():
            if dw == 0:
                cp_after = 0
            else:
                # Inverse logistic from cp_before = 0 (W = 50.0) to W = 50.0 - dw
                target_w = 50.0 - dw
                cp_after = -math.log(100.0 / target_w - 1.0) / WIN_PROB_K
            actual = calculate_move_accuracy(0, None, cp_after, None)
            assert actual == pytest.approx(expected, abs=0.1)

    def test_move_accuracy_clipping_and_extreme_evals(self):
        # Equal & improving -> 100.0
        assert calculate_move_accuracy(0, None, 0, None) == 100.0
        assert calculate_move_accuracy(0, None, 100, None) == 100.0
        # Clipped at 0.0 for delta_w = 100 (raw -1.84)
        assert calculate_move_accuracy(None, 2, None, -2) == 0.0
        # Valid extreme CP and infinities
        assert calculate_move_accuracy(20000, None, -20000, None) == 0.0
        assert calculate_move_accuracy(20000, None, 20000, None) == 100.0
        assert calculate_move_accuracy(float("inf"), None, float("-inf"), None) == 0.0
        # Special classification overrides even with missing evals
        for cls in ("Book Move", "Forced Move", "Best", "Great Move"):
            assert calculate_move_accuracy(None, None, None, None, classification=cls) == 100.0

    def test_game_accuracies_mate_before_lookup_with_none_cp(self):
        # Regression for Defect 1: eval_cp_before=None with valid eval_mate_before=2
        moves = [
            {"ply_number": 1, "eval_cp": 0, "eval_mate": None, "classification": "Good"},
            {
                "ply_number": 2,
                "eval_cp": None,
                "eval_mate": 2,
                "eval_cp_before": None,
                "eval_mate_before": 2,
                "classification": "Inaccuracy",
            },
        ]
        res = calculate_game_accuracies(moves)
        assert res["white"]["accuracy"] == 100.0
        assert res["white"]["acpl"] == 0.0
        # Black stayed in -M2 -> -M2 (0% win% change, 0 CPL)
        assert res["black"]["accuracy"] == 100.0
        assert res["black"]["acpl"] == 0.0

    def test_game_accuracies_before_eval_variants_and_denominators(self):
        # Explicit eval_cp_before=0, both absent fallback, and special classification with None evals
        moves = [
            {"ply_number": 1, "eval_cp": 100, "eval_cp_before": 0, "classification": "Best"},
            {"ply_number": 2, "eval_cp": 100, "classification": "Excellent"},  # fallback to prev 100
            {"ply_number": 3, "eval_cp": None, "eval_mate": None, "eval_cp_before": None, "eval_mate_before": None, "classification": "Book Move"},
        ]
        res = calculate_game_accuracies(moves)
        assert res["white"]["moves_analyzed"] == 1  # Book Move on ply 3 excluded
        assert res["white"]["accuracy"] == 100.0
        # Ply 3 is excluded Book Move so ACPL only averages ply 1 (0 CPL)
        assert res["white"]["acpl"] == 0.0
        assert res["black"]["moves_analyzed"] == 1
        assert res["black"]["accuracy"] == 100.0
        assert res["black"]["acpl"] == 0.0

    # --- Stage 3B-3A: EC-A1 & EC-B3 Regression Tests ---

    def test_ec_a1_missing_eval_gap_does_not_poison_later_moves(self):
        # Ply 1: 20 cp; Ply 2: missing eval; Ply 3: -200 cp (unpaired because ply 2 is missing);
        # Ply 4: -210 cp (valid pair -200 -> -210); Ply 5: -450 cp (valid pair -210 -> -450, blunder)
        moves = [
            {"ply_number": 1, "eval_cp": 20, "classification": "Book Move"},
            {"ply_number": 2, "eval_cp": None, "eval_mate": None, "classification": None},
            {"ply_number": 3, "eval_cp": -200, "classification": "Blunder"},
            {"ply_number": 4, "eval_cp": -210, "classification": "Best"},
            {"ply_number": 5, "eval_cp": -450, "classification": "Mistake"},
        ]
        res = calculate_game_accuracies(moves)
        # White: ply 1 (Book Move excluded), ply 3 (unpaired -> None), ply 5 (valid pair -210 -> -450, 240 CPL)
        assert res["white"]["moves_analyzed"] == 1
        assert res["white"]["accuracy"] < 100.0
        assert res["white"]["acpl"] == 240.0
        # Black: ply 2 (None), ply 4 (valid pair -200 -> -210, Best -> 100.0, 0 CPL)
        assert res["black"]["moves_analyzed"] == 1
        assert res["black"]["accuracy"] == 100.0
        assert res["black"]["acpl"] == 0.0

    def test_ec_a1_explicit_before_eval_works_after_missing_eval_gap(self):
        moves = [
            {"ply_number": 1, "eval_cp": None, "eval_mate": None, "classification": None},
            {"ply_number": 2, "eval_cp": 100, "eval_cp_before": 0, "classification": "Mistake"},
        ]
        res = calculate_game_accuracies(moves)
        assert res["white"]["moves_analyzed"] == 0
        assert res["black"]["moves_analyzed"] == 1
        assert res["black"]["acpl"] == 100.0

    def test_ec_a1_multi_ply_gap_does_not_carry_forward_older_eval(self):
        # Ply 1 then ply 3 (ply 2 absent from list, ply 3 has no eval_cp_before)
        moves = [
            {"ply_number": 1, "eval_cp": 0, "classification": "Best"},
            {"ply_number": 3, "eval_cp": -300, "classification": "Blunder"},
        ]
        res = calculate_game_accuracies(moves)
        assert res["white"]["moves_analyzed"] == 1
        assert res["white"]["accuracy"] == 100.0
        assert res["white"]["acpl"] == 0.0

    def test_ec_b3_null_ply_number_does_not_crash(self):
        moves = [
            {"ply_number": None, "eval_cp": 0, "classification": "Best"},
            {"ply_number": 1, "eval_cp": 20, "classification": "Best"},
            {"ply_number": 2, "eval_cp": -100, "classification": "Mistake"},
        ]
        res = calculate_game_accuracies(moves)
        assert res["white"]["moves_analyzed"] == 1
        assert res["black"]["moves_analyzed"] == 1

