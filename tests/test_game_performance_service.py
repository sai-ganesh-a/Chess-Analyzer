"""Unit tests for the GamePerformanceService."""

import pytest
import chess
from app.services.game_performance_service import (
    detect_position_phase,
    assign_move_phases,
    identify_critical_moments,
    compute_phase_metrics,
    compute_player_skills,
    generate_game_performance_report,
)


class TestGamePerformanceService:
    def test_detect_position_phase_opening(self):
        board = chess.Board(chess.STARTING_FEN)
        assert detect_position_phase(board, ply_number=1) == "opening"

    def test_detect_position_phase_endgame_queens_traded(self):
        # Position with no queens
        fen = "4k3/8/8/8/8/8/8/4K3 w - - 0 1"
        board = chess.Board(fen)
        assert detect_position_phase(board, ply_number=30) == "endgame"

    def test_detect_position_phase_endgame_low_non_pawn_material(self):
        # Rook and bishop each (5 + 3 = 8 points <= 13)
        fen = "r3k3/8/8/8/8/8/8/R3K3 w - - 0 1"
        board = chess.Board(fen)
        assert detect_position_phase(board, ply_number=45) == "endgame"

    def test_detect_position_phase_middlegame(self):
        # Many developed pieces, ply > 20, queens on board
        fen = "r1b1k2r/ppq2ppp/2n1pn2/3p4/1bPP4/2N2N2/PP1BBPPP/R2QK2R w KQkq - 6 9"
        board = chess.Board(fen)
        assert detect_position_phase(board, ply_number=22) == "middlegame"

    def test_identify_critical_moments_blunder_swing(self):
        moves = [
            {"ply_number": 1, "eval_cp": 30, "eval_cp_before": 0, "classification": "Best"},
            {"ply_number": 2, "eval_cp": 20, "eval_cp_before": 30, "classification": "Best"},
            {"ply_number": 3, "eval_cp": -350, "eval_cp_before": 20, "classification": "Blunder", "move_san": "Qxh7"},
        ]
        critical = identify_critical_moments(moves)
        assert len(critical) == 1
        assert critical[0]["ply_number"] == 3
        assert critical[0]["player"] == "White"
        assert critical[0]["classification"] == "Blunder"
        assert critical[0]["centipawn_loss"] >= 150

    def test_generate_game_performance_report_structure(self):
        game_dict = {
            "id": 1,
            "title": "Kasparov vs Topalov",
            "white": "Kasparov",
            "black": "Topalov",
            "result": "1-0",
            "owner_side": "white",
            "opening_name": "Pirc Defense",
            "eco_code": "B07",
        }
        moves = [
            {
                "ply_number": 1,
                "move_san": "e4",
                "move_uci": "e2e4",
                "eval_cp": 25,
                "eval_cp_before": 0,
                "classification": "Book Move",
                "fen_before": chess.STARTING_FEN,
            },
            {
                "ply_number": 2,
                "move_san": "d6",
                "move_uci": "d7d6",
                "eval_cp": 20,
                "eval_cp_before": 25,
                "classification": "Best",
                "fen_before": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
            },
        ]
        report = generate_game_performance_report(game_dict, moves, perspective_side="white")
        assert report["game_info"]["title"] == "Kasparov vs Topalov"
        assert report["game_info"]["perspective_side"] == "white"
        assert "white" in report["performance"]
        assert "black" in report["performance"]
        assert report["performance"]["white"]["accuracy"] is None  # Only Book Move played
        assert report["performance"]["black"]["accuracy"] == 100.0
        assert "opening" in report["performance"]["white"]["phase_metrics"]
        assert "critical_moments" in report

    def test_game_performance_report_acpl_capping_with_mate_blunder(self):
        game_dict = {
            "id": 2,
            "title": "Mate Blunder ACPL Test",
            "white": "Player1",
            "black": "Player2",
            "result": "0-1",
            "owner_side": "white",
        }
        # White has 2 moves:
        # Move 1: ply 1, normal move with 10 CPL (0 -> -10)
        # Move 2: ply 3, mate blunder with 5,970 CPL (+M2 -> -M1)
        moves = [
            {
                "ply_number": 1,
                "move_san": "e4",
                "move_uci": "e2e4",
                "eval_cp": -10,
                "eval_cp_before": 0,
                "classification": "Good",
                "fen_before": chess.STARTING_FEN,
            },
            {
                "ply_number": 2,
                "move_san": "e5",
                "move_uci": "e7e5",
                "eval_cp": -10,
                "eval_cp_before": -10,
                "classification": "Best",
                "fen_before": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
            },
            {
                "ply_number": 3,
                "move_san": "Qh5",
                "move_uci": "d1h5",
                "eval_cp": None,
                "eval_mate": -1,
                "eval_cp_before": None,
                "eval_mate_before": 2,
                "classification": "Blunder",
                "fen_before": "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
            },
        ]
        report = generate_game_performance_report(game_dict, moves, perspective_side="white")
        # White played 2 moves: CPLs are 10 and 5,970.
        # With capping at 1000: (10 + 1000) / 2 = 505.0
        assert report["performance"]["white"]["acpl"] == 505.0
        # Phase metrics (opening) also capped:
        opening_metrics = report["performance"]["white"]["phase_metrics"]["opening"]
        assert opening_metrics["avg_cpl"] == 505.0
        # Critical moment still preserves the raw CPL of 5,970:
        critical_moments = report["critical_moments"]
        assert len(critical_moments) >= 1
        mate_crit = [c for c in critical_moments if c["ply_number"] == 3][0]
        assert mate_crit["centipawn_loss"] == 5970

    # --- Stage 3B-1: Player Skill Metrics Tests ---

    def test_compute_player_skills_empty_input(self):
        pm = compute_phase_metrics([], target_player="white")
        skills = compute_player_skills([], "white", pm, None)
        assert skills["accuracy"] is None
        assert skills["opening"] is None
        assert skills["endgame"] is None
        assert skills["tactics"] is None
        assert skills["consistency"] is None

    def test_compute_player_skills_one_and_two_move_consistency_fallback(self):
        moves_1 = [
            {"ply_number": 1, "eval_cp_before": 0, "eval_cp": -500, "classification": "Blunder", "phase": "opening"},
        ]
        pm_1 = compute_phase_metrics(moves_1, "white")
        sk_1 = compute_player_skills(moves_1, "white", pm_1, pm_1["opening"]["accuracy"])
        assert sk_1["consistency"] == pm_1["opening"]["accuracy"] == 18.1

        moves_2 = [
            {"ply_number": 1, "eval_cp_before": 0, "eval_cp": 0, "classification": "Best", "phase": "opening"},
            {"ply_number": 3, "eval_cp_before": 0, "eval_cp": -500, "classification": "Blunder", "phase": "opening"},
        ]
        pm_2 = compute_phase_metrics(moves_2, "white")
        sk_2 = compute_player_skills(moves_2, "white", pm_2, pm_2["opening"]["accuracy"])
        assert sk_2["consistency"] == round((100.0 + 18.1) / 2, 1)

    def test_compute_player_skills_three_plus_moves_and_identical_blunders(self):
        import math
        # 3 identical blunders -> std_dev = 0.0, capped at mean_acc = 18.1 (EC-D1)
        blunder_moves = [
            {"ply_number": 1, "eval_cp_before": 0, "eval_cp": -500, "classification": "Blunder", "phase": "opening"},
            {"ply_number": 3, "eval_cp_before": 0, "eval_cp": -500, "classification": "Blunder", "phase": "opening"},
            {"ply_number": 5, "eval_cp_before": 0, "eval_cp": -500, "classification": "Blunder", "phase": "opening"},
        ]
        pm_b = compute_phase_metrics(blunder_moves, "white")
        sk_b = compute_player_skills(blunder_moves, "white", pm_b, pm_b["opening"]["accuracy"])
        assert sk_b["consistency"] == 18.1
        assert sk_b["tactics"] == 0.0

        # 3 varied moves: 100.0, 100.0, 18.1
        varied = [
            {"ply_number": 1, "eval_cp_before": 0, "eval_cp": 0, "classification": "Best", "phase": "opening"},
            {"ply_number": 3, "eval_cp_before": 0, "eval_cp": 0, "classification": "Best", "phase": "opening"},
            {"ply_number": 5, "eval_cp_before": 0, "eval_cp": -500, "classification": "Blunder", "phase": "opening"},
        ]
        accs = [100.0, 100.0, 18.1]
        mean = sum(accs) / 3
        std = math.sqrt(sum((x - mean) ** 2 for x in accs) / 3)
        expected_cons = max(0.0, min(100.0, round(100.0 - std * 1.5, 1)))
        pm_v = compute_phase_metrics(varied, "white")
        sk_v = compute_player_skills(varied, "white", pm_v, pm_v["opening"]["accuracy"])
        assert sk_v["consistency"] == expected_cons

    def test_compute_player_skills_tactics_mix_and_clamping(self):
        # Mix: 1 blunder (22), 1 missed win (18), 1 mistake (10), 1 inaccuracy (3.5), 6 best (0) -> 10 moves
        # penalty = (22 + 18 + 10 + 3.5) / 10 * 10 = 53.5 -> tactics = 46.5
        moves = [
            {"ply_number": 1, "eval_cp_before": 0, "eval_cp": -500, "classification": "Blunder", "phase": "opening"},
            {"ply_number": 3, "eval_cp_before": 400, "eval_cp": 0, "classification": "Missed win", "phase": "opening"},
            {"ply_number": 5, "eval_cp_before": 100, "eval_cp": -100, "classification": "Mistake", "phase": "opening"},
            {"ply_number": 7, "eval_cp_before": 50, "eval_cp": -50, "classification": "Inaccuracy", "phase": "opening"},
        ] + [
            {"ply_number": 9 + 2 * i, "eval_cp_before": 0, "eval_cp": 0, "classification": "Best", "phase": "middlegame"}
            for i in range(6)
        ]
        pm = compute_phase_metrics(moves, "white")
        sk = compute_player_skills(moves, "white", pm, 80.0)
        assert sk["tactics"] == 46.5

    def test_compute_player_skills_endgame_min_and_mate_only_and_missing(self):
        # 1 endgame move -> endgame skill is None; 2 endgame moves -> endgame skill populated
        one_end = [{"ply_number": 1, "eval_cp_before": 0, "eval_cp": 0, "classification": "Best", "phase": "endgame"}]
        pm_1 = compute_phase_metrics(one_end, "white")
        assert compute_player_skills(one_end, "white", pm_1, 100.0)["endgame"] is None

        two_end = [
            {"ply_number": 1, "eval_cp_before": 0, "eval_cp": 0, "classification": "Best", "phase": "endgame"},
            {"ply_number": 3, "eval_cp_before": 0, "eval_cp": 0, "classification": "Best", "phase": "endgame"},
        ]
        pm_2 = compute_phase_metrics(two_end, "white")
        assert compute_player_skills(two_end, "white", pm_2, 100.0)["endgame"] == 100.0

        # Mate-only move (eval_cp=None, eval_mate=2, classification=None) -> included in tactics (EC-C1)
        mate_only = [
            {"ply_number": 1, "eval_cp_before": None, "eval_mate_before": 3, "eval_cp": None, "eval_mate": 2, "classification": None, "phase": "endgame"},
        ]
        pm_m = compute_phase_metrics(mate_only, "white")
        sk_m = compute_player_skills(mate_only, "white", pm_m, 100.0)
        assert sk_m["tactics"] == 100.0
        assert sk_m["consistency"] == 100.0

        # Missing classification and missing evaluation
        missing = [{"ply_number": 1, "eval_cp_before": None, "eval_cp": None, "classification": None, "phase": "opening"}]
        pm_miss = compute_phase_metrics(missing, "white")
        sk_miss = compute_player_skills(missing, "white", pm_miss, None)
        assert sk_miss["tactics"] is None
        assert sk_miss["consistency"] is None

    # --- Stage 3B-3A: EC-B1, EC-B2, EC-B3, EC-F1 Regression Tests ---

    def test_ec_b1_delivered_checkmate_not_flagged_as_critical_moment(self):
        moves = [
            {"ply_number": 1, "eval_cp": None, "eval_mate": 2, "eval_cp_before": None, "eval_mate_before": 3, "classification": "Best", "move_san": "Qh5+"},
            {"ply_number": 3, "eval_cp": None, "eval_mate": 0, "eval_cp_before": None, "eval_mate_before": 1, "classification": "Best", "move_san": "Qxf7#"},
        ]
        assert identify_critical_moments(moves) == []

        # Losing-mate transition (+M2 -> -M1) still triggers critical moment
        losing_mate = [
            {"ply_number": 3, "eval_cp": None, "eval_mate": -1, "eval_cp_before": None, "eval_mate_before": 2, "classification": "Blunder", "move_san": "Qh1??"},
        ]
        crit = identify_critical_moments(losing_mate)
        assert len(crit) == 1
        assert crit[0]["ply_number"] == 3

    def test_ec_b2_critical_moments_sorting_and_explicit_none_before(self):
        # Unsorted moves + explicit eval_cp_before=None on ply 2
        moves = [
            {"ply_number": 2, "eval_cp": 800, "eval_cp_before": None, "classification": "Blunder", "move_san": "g5??"},
            {"ply_number": 1, "eval_cp": 300, "classification": "Best", "move_san": "e4"},
        ]
        crit = identify_critical_moments(moves)
        assert len(crit) == 1
        assert crit[0]["ply_number"] == 2
        assert crit[0]["centipawn_loss"] == 500

        # Missing before-evaluation across a ply gap does not fabricate CP loss
        gap_moves = [
            {"ply_number": 1, "eval_cp": 300, "classification": "Best"},
            {"ply_number": 3, "eval_cp": -300, "classification": "Excellent"},
        ]
        assert identify_critical_moments(gap_moves) == []

        # Duplicate ply numbers handled deterministically
        dup_moves = [
            {"ply_number": 2, "eval_cp": 400, "eval_cp_before": 0, "classification": "Blunder", "move_san": "a6"},
            {"ply_number": 2, "eval_cp": 500, "eval_cp_before": 0, "classification": "Blunder", "move_san": "b6"},
        ]
        dup_crit = identify_critical_moments(dup_moves)
        assert [c["move_san"] for c in dup_crit] == ["a6", "b6"]

    def test_ec_b3_null_ply_number_safe_in_performance_service(self):
        board = chess.Board(chess.STARTING_FEN)
        assert detect_position_phase(board, ply_number=None) == "middlegame"

        moves = [
            {"ply_number": None, "eval_cp": 0, "classification": "Best", "fen_before": chess.STARTING_FEN},
            {"ply_number": 1, "eval_cp": 20, "classification": "Best", "fen_before": chess.STARTING_FEN},
            {"ply_number": 2, "eval_cp": 400, "classification": "Blunder", "fen_before": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"},
        ]
        annotated = assign_move_phases(moves)
        assert len(annotated) == 3
        crit = identify_critical_moments(annotated)
        assert len(crit) == 1
        assert crit[0]["ply_number"] == 2
        pm = compute_phase_metrics(annotated, target_player="white")
        assert pm["opening"]["moves_analyzed"] == 1

    def test_ec_f1_detect_position_phase_backrank_minor_validation(self):
        # 1. Valid minor pieces: White b1 knight and Black g8 knight (2 minors, queens+rooks on board) -> opening
        b_valid = chess.Board("3qk1nr/pppppppp/8/8/8/8/PPPPPPPP/1N1QK2R w Kk - 0 1")
        assert detect_position_phase(b_valid, ply_number=6) == "opening"

        # 2. Kings on b1/g8 do NOT count as minor pieces -> middlegame
        b_kings = chess.Board("r2q2k1/pppppppp/8/8/8/8/PPPPPPPP/1K1Q3R w - - 0 1")
        assert detect_position_phase(b_kings, ply_number=6) == "middlegame"

        # 3. Rooks on b1/g8 do NOT count as minor pieces -> middlegame
        b_rooks = chess.Board("3qk1r1/pppppppp/8/8/8/8/PPPPPPPP/1R1QK2R w - - 0 1")
        assert detect_position_phase(b_rooks, ply_number=6) == "middlegame"

        # 4. Wrong-color minor pieces on b1 (Black knight) and g8 (White knight) do NOT count -> middlegame
        b_wrong_color = chess.Board("3qk1Nr/pppppppp/8/8/8/8/PPPPPPPP/1n1QK2R w - - 0 1")
        assert detect_position_phase(b_wrong_color, ply_number=6) == "middlegame"

    # --- Stage 3B-3C-1: EC-C1 Mate-Only Tactics Denominator Tests ---

    def test_ec_c1_unclassified_mate_only_positive_negative_zero(self):
        # Positive, negative, and zero mate values (eval_mate == 0 must not fail truthiness check)
        mate_moves = [
            {"ply_number": 1, "eval_cp_before": None, "eval_mate_before": 3, "eval_cp": None, "eval_mate": 2, "classification": None, "phase": "endgame"},
            {"ply_number": 3, "eval_cp_before": None, "eval_mate_before": -2, "eval_cp": None, "eval_mate": -1, "classification": None, "phase": "endgame"},
            {"ply_number": 5, "eval_cp_before": None, "eval_mate_before": 1, "eval_cp": None, "eval_mate": 0, "classification": None, "phase": "endgame"},
        ]
        pm = compute_phase_metrics(mate_moves, "white")
        sk = compute_player_skills(mate_moves, "white", pm, 100.0)
        assert sk["tactics"] == 100.0

        # Single eval_mate=0 unclassified move
        zero_mate = [
            {"ply_number": 1, "eval_cp_before": None, "eval_mate_before": 1, "eval_cp": None, "eval_mate": 0, "classification": None, "phase": "endgame"},
        ]
        pm_z = compute_phase_metrics(zero_mate, "white")
        assert compute_player_skills(zero_mate, "white", pm_z, 100.0)["tactics"] == 100.0

    def test_ec_c1_mixed_cp_and_unclassified_mate_only_denominator(self):
        # 1 Mistake (10 penalty) + 3 Best + 1 unclassified mate-only = 5 moves -> 100 - (10 * 10 / 5) = 80.0
        # Plus 1 move missing both eval_cp and eval_mate without classification -> excluded (denominator stays 5)
        moves = [
            {"ply_number": 1, "eval_cp_before": 100, "eval_cp": -100, "classification": "Mistake", "phase": "middlegame"},
            {"ply_number": 3, "eval_cp_before": 0, "eval_cp": 0, "classification": "Best", "phase": "middlegame"},
            {"ply_number": 5, "eval_cp_before": 0, "eval_cp": 0, "classification": "Best", "phase": "middlegame"},
            {"ply_number": 7, "eval_cp_before": 0, "eval_cp": 0, "classification": "Best", "phase": "middlegame"},
            {"ply_number": 9, "eval_cp_before": None, "eval_mate_before": 2, "eval_cp": None, "eval_mate": 1, "classification": None, "phase": "endgame"},
            {"ply_number": 11, "eval_cp_before": None, "eval_mate_before": None, "eval_cp": None, "eval_mate": None, "classification": None, "phase": "endgame"},
        ]
        pm = compute_phase_metrics(moves, "white")
        sk = compute_player_skills(moves, "white", pm, 80.0)
        assert sk["tactics"] == 80.0

    def test_ec_c1_missing_both_evals_excluded_unless_classified(self):
        # Unclassified with both evals None -> excluded (tactics is None)
        unclassified_none = [
            {"ply_number": 1, "eval_cp": None, "eval_mate": None, "classification": None, "phase": "opening"},
        ]
        pm_u = compute_phase_metrics(unclassified_none, "white")
        assert compute_player_skills(unclassified_none, "white", pm_u, None)["tactics"] is None

        # Classified with both evals None -> included
        classified_none = [
            {"ply_number": 1, "eval_cp": None, "eval_mate": None, "classification": "Mistake", "phase": "opening"},
        ]
        pm_c = compute_phase_metrics(classified_none, "white")
        assert compute_player_skills(classified_none, "white", pm_c, None)["tactics"] == 0.0

    # --- Stage 3B-3C-2: EC-C2 Book/Forced Exclusion from Tactics Denominator ---

    def test_ec_c2_book_and_forced_moves_excluded_from_tactics(self):
        # 5 Book + 2 Forced + 1 Blunder (22.0 penalty) + 2 Best = 10 moves, 3 eligible
        # Expected: 100.0 - (22.0 / 3) * 10.0 = 26.7
        eligible_only = [
            {"ply_number": 11, "eval_cp_before": 0, "eval_cp": -500, "classification": "Blunder", "phase": "middlegame"},
            {"ply_number": 17, "eval_cp_before": 0, "eval_cp": 0, "classification": "Best", "phase": "middlegame"},
            {"ply_number": 19, "eval_cp_before": 0, "eval_cp": 0, "classification": "Best", "phase": "middlegame"},
        ]
        with_book_forced = [
            {"ply_number": 2 * i + 1, "eval_cp_before": 0, "eval_cp": 0, "classification": "Book Move", "phase": "opening"}
            for i in range(5)
        ] + [
            {"ply_number": 13, "eval_cp_before": 0, "eval_cp": 0, "classification": "Forced Move", "phase": "middlegame"},
            {"ply_number": 15, "eval_cp_before": 0, "eval_cp": 0, "classification": "Forced Move", "phase": "middlegame"},
        ] + eligible_only

        pm_full = compute_phase_metrics(with_book_forced, "white")
        sk_full = compute_player_skills(with_book_forced, "white", pm_full, 91.8)
        pm_elig = compute_phase_metrics(eligible_only, "white")
        sk_elig = compute_player_skills(eligible_only, "white", pm_elig, 72.7)

        assert sk_full["tactics"] == 26.7
        assert sk_full["tactics"] == sk_elig["tactics"]

    def test_ec_c2_only_book_and_forced_moves_returns_none_tactics(self):
        moves = [
            {"ply_number": 1, "eval_cp_before": 0, "eval_cp": 0, "classification": "Book Move", "phase": "opening"},
            {"ply_number": 3, "eval_cp_before": 0, "eval_cp": 0, "classification": "Book Move", "phase": "opening"},
            {"ply_number": 5, "eval_cp_before": 0, "eval_cp": 0, "classification": "Forced Move", "phase": "opening"},
        ]
        pm = compute_phase_metrics(moves, "white")
        sk = compute_player_skills(moves, "white", pm, 100.0)
        assert sk["tactics"] is None
        assert sk["accuracy"] == 100.0
        assert sk["opening"] is None
        assert sk["consistency"] is None

    def test_ec_c2_mixed_cp_and_mate_with_book_forced_preserves_ec_c1(self):
        # 1 Mistake (10.0) + 2 Best + 1 unclassified mate=0 (EC-C1) + 2 Book + 1 Forced -> 4 eligible
        # Expected: 100.0 - (10.0 / 4) * 10.0 = 75.0
        moves = [
            {"ply_number": 1, "eval_cp_before": 0, "eval_cp": 0, "classification": "Book Move", "phase": "opening"},
            {"ply_number": 3, "eval_cp_before": 0, "eval_cp": 0, "classification": "Book Move", "phase": "opening"},
            {"ply_number": 5, "eval_cp_before": 0, "eval_cp": 0, "classification": "Forced Move", "phase": "middlegame"},
            {"ply_number": 7, "eval_cp_before": 100, "eval_cp": -100, "classification": "Mistake", "phase": "middlegame"},
            {"ply_number": 9, "eval_cp_before": 0, "eval_cp": 0, "classification": "Best", "phase": "middlegame"},
            {"ply_number": 11, "eval_cp_before": 0, "eval_cp": 0, "classification": "Best", "phase": "middlegame"},
            {"ply_number": 13, "eval_cp_before": None, "eval_mate_before": 1, "eval_cp": None, "eval_mate": 0, "classification": None, "phase": "endgame"},
        ]
        pm = compute_phase_metrics(moves, "white")
        sk = compute_player_skills(moves, "white", pm, 85.0)
        assert sk["tactics"] == 75.0

    def test_ec_c2_missing_evaluations_with_book_and_forced(self):
        # Unclassified None evals + Book + Forced -> tactics is None
        moves_none = [
            {"ply_number": 1, "eval_cp": None, "eval_mate": None, "classification": "Book Move", "phase": "opening"},
            {"ply_number": 3, "eval_cp": None, "eval_mate": None, "classification": "Forced Move", "phase": "opening"},
            {"ply_number": 5, "eval_cp": None, "eval_mate": None, "classification": None, "phase": "opening"},
        ]
        pm_n = compute_phase_metrics(moves_none, "white")
        assert compute_player_skills(moves_none, "white", pm_n, 100.0)["tactics"] is None

        # Adding 1 classified Inaccuracy (3.5 penalty) with None evals -> 100.0 - 35.0 = 65.0
        moves_inacc = moves_none + [
            {"ply_number": 7, "eval_cp": None, "eval_mate": None, "classification": "Inaccuracy", "phase": "middlegame"},
        ]
        pm_i = compute_phase_metrics(moves_inacc, "white")
        assert compute_player_skills(moves_inacc, "white", pm_i, 100.0)["tactics"] == 65.0

    # --- Stage 3B-3C-3: EC-D1 Consistency Profiles A-G ---

    def test_ec_d1_consistency_profiles_a_through_g(self):
        from unittest.mock import patch

        cases = [
            ("Profile A (Strong consistent)", [95.0, 93.0, 97.0, 94.0, 96.0, 92.0], 94.5),
            ("Profile B (Repeated blunders)", [18.1, 18.1, 18.1, 18.1, 18.1, 18.1], 18.1),
            ("Profile C (Highly inconsistent)", [95.0, 20.0, 90.0, 15.0, 88.0, 25.0], 46.5),
            ("Profile D (Moderately consistent good)", [80.0, 75.0, 85.0, 78.0, 82.0, 76.0], 79.3),
            ("Profile E (Moderately consistent weak)", [45.0, 40.0, 50.0, 43.0, 48.0, 42.0], 44.7),
            ("Profile F1 (One move)", [80.0], 80.0),
            ("Profile F2 (Two moves)", [80.0, 60.0], 70.0),
            ("Profile G (Empty)", [], None),
        ]
        empty_pm = {"opening": {"accuracy": None}, "endgame": {"moves_analyzed": 0, "accuracy": None}}
        for label, acc_seq, expected in cases:
            moves = [
                {"ply_number": 2 * i + 1, "eval_cp_before": 0, "eval_cp": 0, "classification": "Good", "phase": "middlegame"}
                for i in range(len(acc_seq))
            ]
            overall = round(sum(acc_seq) / len(acc_seq), 1) if acc_seq else None
            with patch("app.services.game_performance_service.calculate_move_accuracy", side_effect=acc_seq):
                sk = compute_player_skills(moves, "white", empty_pm, overall)
            assert sk["consistency"] == expected, f"{label}: expected {expected}, got {sk['consistency']}"
