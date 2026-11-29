"""Tests for Step 4: consistent, repeatable engine searches."""

from __future__ import annotations

from pathlib import Path
import chess

from app import create_app
from app.services.analysis_service import analyze_game_sequential
from app.services.engine_service import engine_service
from app.services.pgn_service import parse_pgn


def test_same_position_analyzed_twice_returns_identical_depth_and_eval(app):
    """Analyzing the same position twice (with Threads=1 and ucinewgame) returns identical depth and eval."""
    fen = "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3"
    with app.app_context():
        orig_threads = engine_service._configured_options.get("Threads")
        try:
            engine_service.shutdown()
            engine_service._configured_options["Threads"] = 1
            engine_service.clear_cache()
            lines_1 = engine_service.analyze_fen(fen, game=object())
            engine_service.clear_cache()
            lines_2 = engine_service.analyze_fen(fen, game=object())

            assert len(lines_1) == len(lines_2) == app.config["ANALYSIS_MULTIPV"]
            assert lines_1[0].depth == lines_2[0].depth
            assert lines_1[0].depth >= app.config["ANALYSIS_DEPTH"]
            assert lines_1[0].eval_cp == lines_2[0].eval_cp
            assert lines_1[0].best_move_uci == lines_2[0].best_move_uci
        finally:
            engine_service.shutdown()
            if orig_threads is not None:
                engine_service._configured_options["Threads"] = orig_threads


def test_baseline_games_reach_analysis_depth():
    """All non-mate positions in the 3 baseline games reach >= ANALYSIS_DEPTH."""
    app = create_app("development")
    target_depth = app.config["ANALYSIS_DEPTH"]
    data_dir = Path(__file__).resolve().parent / "data"

    with app.app_context():
        try:
            for name in ("scholars_mate.pgn", "fools_mate.pgn", "fried_liver.pgn"):
                parsed = parse_pgn((data_dir / name).read_text(encoding="utf-8"))
                # Verify analyze_game_sequential runs cleanly
                results = analyze_game_sequential(parsed["moves"])
                assert len(results) == len(parsed["moves"])

                # Verify each non-mate position in cache reached >= target_depth
                for r in results:
                    if r["eval_mate_before"] is None:
                        lines = engine_service.analyze_fen(r["fen_before"])
                        assert lines[0].depth >= target_depth, (
                            f"{name} ply {r['ply_number']} reached depth {lines[0].depth} < {target_depth}"
                        )
        finally:
            engine_service.shutdown()
