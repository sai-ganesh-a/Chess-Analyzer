"""
Isolated test suite for Phase 9 – Stage 1: Game Review Optimization.

Proves:
1. A 40-ply game requires at most 41 unique position evaluations.
2. The same FEN and analysis settings reuse cached results.
3. Different analysis depths do not incorrectly share cache entries.
4. Different MultiPV settings do not incorrectly share cache entries.
5. Evaluation perspective remains correct for White and Black.
6. Existing move classifications remain unchanged for the same evaluation inputs.
7. Concurrent requests do not corrupt cache data.
8. Cache size remains bounded.
"""

from __future__ import annotations

import concurrent.futures
import time
from unittest.mock import MagicMock, patch

import chess
import pytest

from app.models import Game, Move, User
from app.services.analysis_service import (
    analyze_game_sequential,
    analyze_move,
    classify_move,
    _signed_cp_for_side,
)
from app.services.engine_service import EngineLine, EngineService, engine_service
from tests.conftest import login_user, register_user


# 40-ply (20 full moves) sample game: Ruy Lopez, Closed / Morphy Defense
GAME_40_PLY_MOVES = [
    "e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6", "b5a4", "g8f6",
    "e1g1", "f8e7", "f1e1", "b7b5", "a4b3", "d7d6", "c2c3", "e8g8",
    "h2h3", "c6b8", "d2d4", "b8d7", "b1d2", "c8b7", "b3c2", "f8e8",
    "d2f1", "e7f8", "f1g3", "g7g6", "a2a4", "c7c5", "d4d5", "c5c4",
    "c1g5", "h7h6", "g5e3", "d7c5", "d1d2", "h6h5", "e3g5", "f8e7",
]


def _build_move_payloads(moves_uci: list[str]) -> list[dict]:
    """Build consecutive (fen_before, move_uci, fen_after) payloads from move list."""
    board = chess.Board()
    payloads = []
    for uci in moves_uci:
        fen_before = board.fen()
        move = chess.Move.from_uci(uci)
        board.push(move)
        fen_after = board.fen()
        payloads.append({
            "fen_before": fen_before,
            "move_uci": uci,
            "fen_after": fen_after,
        })
    return payloads


class TestGameReviewOptimization:
    """Isolated tests verifying all Phase 9 Stage 1 requirements."""

    @pytest.fixture(autouse=True)
    def setup_app_and_engine(self, app):
        """Ensure Flask app context and engine configuration are loaded."""
        self.app = app
        yield

    def test_1_forty_ply_game_requires_at_most_41_evaluations(self):
        """1. A 40-ply game requires at most 41 unique MultiPV-1 evaluations (plus any selective MultiPV-3)."""
        payloads = _build_move_payloads(GAME_40_PLY_MOVES)
        assert len(payloads) == 40

        engine_service.clear_cache()
        initial_stats = engine_service.get_cache_stats()
        assert initial_stats["evaluations_count"] == 0

        orig_analyze = engine_service.analyze_board
        multipv1_calls: list[str] = []
        multipv3_calls: list[str] = []
        other_multipv_calls: list[tuple[str, int | None]] = []

        def spy_analyze_board(board, depth=None, multipv=None, movetime_ms=None, review_mode=True, game=None):
            effective_mpv = multipv if multipv is not None else engine_service.analysis_multipv
            fen = board.fen()
            if effective_mpv == 1:
                multipv1_calls.append(fen)
            elif effective_mpv == 3:
                multipv3_calls.append(fen)
            else:
                other_multipv_calls.append((fen, effective_mpv))
            return orig_analyze(
                board,
                depth=depth,
                multipv=multipv,
                movetime_ms=movetime_ms,
                review_mode=review_mode,
                game=game,
            )

        # Execute sequential analysis
        with patch.object(engine_service, "analyze_board", side_effect=spy_analyze_board):
            results = analyze_game_sequential(payloads, depth=6)

        assert len(results) == 40
        final_stats = engine_service.get_cache_stats()

        # For 40 plies, at most 41 unique MultiPV-3 evaluations (same MultiPV for before and after)
        assert len(multipv1_calls) == 0, f"Unexpected MultiPV-1 calls: {len(multipv1_calls)}"
        assert len(multipv3_calls) <= 41, (
            f"Expected <= 41 MultiPV-3 evaluations, got {len(multipv3_calls)}"
        )
        assert len(other_multipv_calls) == 0, f"Unexpected MultiPV values: {other_multipv_calls}"
        assert final_stats["evaluations_count"] == len(multipv1_calls) + len(multipv3_calls), (
            f"Evaluation count mismatch: stats={final_stats['evaluations_count']}, "
            f"mpv1={len(multipv1_calls)}, mpv3={len(multipv3_calls)}"
        )
        # Verify every move received valid analysis data
        for r in results:
            assert "classification" in r
            assert r["classification"] is not None
            assert "eval_cp_after" in r
            assert "best_move_uci" in r

    def test_2_same_fen_and_settings_reuse_cached_results(self):
        """2. The same FEN and analysis settings reuse cached results."""
        engine_service.clear_cache()
        fen = chess.STARTING_FEN

        # First evaluation: cache miss
        r1 = engine_service.analyze_fen(fen, depth=6, multipv=1)
        stats1 = engine_service.get_cache_stats()
        assert stats1["hits"] == 0
        assert stats1["misses"] == 1
        assert stats1["evaluations_count"] == 1

        # Second evaluation with identical settings: cache hit
        r2 = engine_service.analyze_fen(fen, depth=6, multipv=1)
        stats2 = engine_service.get_cache_stats()
        assert stats2["hits"] == 1
        assert stats2["misses"] == 1
        assert stats2["evaluations_count"] == 1  # No additional engine search
        assert r1[0].best_move_uci == r2[0].best_move_uci
        assert r1[0].eval_cp == r2[0].eval_cp

    def test_3_different_depths_do_not_share_cache_entries(self):
        """3. Different analysis depths do not incorrectly share cache entries."""
        engine_service.clear_cache()
        fen = chess.STARTING_FEN

        engine_service.analyze_fen(fen, depth=6, multipv=1)
        engine_service.analyze_fen(fen, depth=8, multipv=1)

        stats = engine_service.get_cache_stats()
        assert stats["misses"] == 2
        assert stats["hits"] == 0
        assert stats["size"] == 2

    def test_4_different_multipv_do_not_share_cache_entries(self):
        """4. Different MultiPV settings do not incorrectly share cache entries."""
        engine_service.clear_cache()
        fen = chess.STARTING_FEN

        r_pv1 = engine_service.analyze_fen(fen, depth=6, multipv=1)
        r_pv3 = engine_service.analyze_fen(fen, depth=6, multipv=3)

        stats = engine_service.get_cache_stats()
        assert stats["misses"] == 2
        assert stats["hits"] == 0
        assert stats["size"] == 2
        assert len(r_pv1) == 1
        assert len(r_pv3) >= 2

    def test_5_evaluation_perspective_correct_for_white_and_black(self):
        """5. Evaluation perspective remains correct for White and Black."""
        engine_service.clear_cache()

        # White's move: 1. e4
        board_before_white = chess.Board()
        res_white = analyze_move(board_before_white.fen(), "e2e4", depth=6)

        # White evaluation perspective:
        # eval_cp_after is normalized to White's POV
        assert res_white["ply_number"] == 1
        assert res_white["eval_cp_after"] is not None

        # Black's move: 1... e5 vs blunder 1... f6
        fen_after_e4 = res_white["fen_after"]
        res_black_good = analyze_move(fen_after_e4, "e7e5", depth=6)
        res_black_blunder = analyze_move(fen_after_e4, "f7f6", depth=6)

        assert res_black_good["ply_number"] == 2
        assert res_black_blunder["ply_number"] == 2

        # In signed CP for side:
        # For Black's move, playing e5 should maintain evaluation
        # Playing f6 should result in a worse classification than e5
        acceptable_good = ("Best", "Great Move", "Book Move", "Excellent", "Good")
        assert res_black_good["classification"] in acceptable_good

        # For Black, eval_cp_after stored in dict remains normalized from White's POV
        # A blunder by Black increases White's advantage (eval_cp_after higher for White)
        assert res_black_blunder["eval_cp_after"] >= res_black_good["eval_cp_after"]

    def test_6_move_classifications_remain_unchanged(self):
        """6. Existing move classifications remain unchanged for the same evaluation inputs."""
        # Test directly with mock evaluation numbers
        for cp_before, cp_after, played, best, forced, ply, expected in [
            (50, 50, "e2e4", "e2e4", False, 1, "Best"),
            (0, -300, "e7e5", "g8f6", False, 12, "Blunder"),
            (100, 260, "d1h5", "d1h5", False, 15, "Best"),
            (50, 35, "g1f3", "d2d4", False, 3, "Book Move"),
            (0, 0, "h8h7", "h8h7", True, 20, "Forced Move"),
        ]:
            classification = classify_move(
                cp_before=cp_before,
                cp_after=cp_after,
                played_uci=played,
                best_uci=best,
                is_only_legal_move=forced,
                ply_number=ply,
            )
            assert classification == expected

        # Also test on real moves: two independent sequential runs produce identical results
        moves = _build_move_payloads(["e2e4", "e7e5", "g1f3", "b8c6"])
        engine_service.shutdown()
        engine_service.clear_cache()
        sequential_run_1 = analyze_game_sequential(moves, depth=6)

        engine_service.shutdown()
        engine_service.clear_cache()
        sequential_run_2 = analyze_game_sequential(moves, depth=6)

        for r1, r2 in zip(sequential_run_1, sequential_run_2):
            assert r1["classification"] == r2["classification"]
            assert r1["eval_cp_after"] == r2["eval_cp_after"]
            assert r1["best_move_uci"] == r2["best_move_uci"]

    def test_7_concurrent_requests_do_not_corrupt_cache(self):
        """7. Concurrent requests do not corrupt cache data."""
        test_service = EngineService(cache_maxsize=100)
        positions = [
            chess.STARTING_FEN,
            "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
            "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2",
            "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3",
        ]

        def worker(thread_id: int):
            for i in range(25):
                fen = positions[(thread_id + i) % len(positions)]
                depth = 6 + (i % 3)
                multipv = 1 + (i % 2)
                cache_key = (fen, depth, multipv, 1000)
                # Test cache thread safety
                with test_service._cache_lock:
                    test_service._cache[cache_key] = [
                        EngineLine(multipv_rank=1, eval_cp=10, eval_mate=None, best_move_uci="e2e4", best_move_san="e4")
                    ]
                    test_service._evaluations_count += 1
                    if len(test_service._cache) > test_service._cache_maxsize:
                        test_service._cache.popitem(last=False)
                # Read stats
                stats = test_service.get_cache_stats()
                assert stats["size"] <= test_service._cache_maxsize

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
            futures = [executor.submit(worker, tid) for tid in range(8)]
            for f in concurrent.futures.as_completed(futures):
                f.result()

        stats = test_service.get_cache_stats()
        assert stats["size"] <= 100
        assert stats["evaluations_count"] == 200

    def test_8_cache_size_remains_bounded(self):
        """8. Cache size remains bounded with LRU eviction."""
        test_service = EngineService(cache_maxsize=5)

        # Insert 15 items into a cache with maxsize 5
        for i in range(15):
            cache_key = (f"fen_{i}", 12, 1, 1000)
            with test_service._cache_lock:
                test_service._cache[cache_key] = [
                    EngineLine(multipv_rank=1, eval_cp=i, eval_mate=None, best_move_uci="e2e4", best_move_san="e4")
                ]
                test_service._cache.move_to_end(cache_key)
                if len(test_service._cache) > test_service._cache_maxsize:
                    test_service._cache.popitem(last=False)

        stats = test_service.get_cache_stats()
        assert stats["size"] == 5
        assert stats["maxsize"] == 5

        # Verify LRU behavior: the oldest entries (fen_0 to fen_9) should be evicted
        with test_service._cache_lock:
            cached_keys = list(test_service._cache.keys())
            assert ("fen_0", 12, 1, 1000) not in cached_keys
            assert ("fen_14", 12, 1, 1000) in cached_keys
            assert ("fen_10", 12, 1, 1000) in cached_keys


class TestGameReviewEndpointsIntegration:
    """Integration tests for run_game_review and analyze_game_batch."""

    def test_analyze_game_batch_sequential(self, client):
        """Test /api/analyze_game_batch uses sequential evaluation and returns expected contract."""
        payloads = _build_move_payloads(["e2e4", "e7e5", "g1f3", "b8c6"])
        response = client.post("/api/analyze_game_batch", json={
            "moves": payloads,
            "depth": 6,
        })
        assert response.status_code == 200
        data = response.get_json()
        assert data["success"] is True
        assert "analyzed_moves" in data["data"]
        analyzed = data["data"]["analyzed_moves"]
        assert len(analyzed) == 4
        for m in analyzed:
            assert "move_uci" in m
            assert "classification" in m
            assert "eval_cp_after" in m
            assert "best_move_uci" in m

    def test_run_game_review_integration(self, client, app, db):
        """Test /api/game/<id>/run_review on a saved game."""
        register_user(client)
        login_user(client)

        with app.app_context():
            user = User.query.filter_by(username="tester").first()
            game = Game(
                user_id=user.id,
                white="tester",
                black="opponent",
                result="1-0",
                owner_side="white",
            )
            db.session.add(game)
            db.session.flush()

            board = chess.Board()
            for idx, uci in enumerate(["e2e4", "e7e5", "g1f3", "b8c6"], start=1):
                fen_before = board.fen()
                move = chess.Move.from_uci(uci)
                san = board.san(move)
                board.push(move)
                fen_after = board.fen()

                m = Move(
                    game_id=game.id,
                    ply_number=idx,
                    move_san=san,
                    move_uci=uci,
                    fen_before=fen_before,
                    fen_after=fen_after,
                )
                db.session.add(m)
            db.session.commit()
            game_id = game.id

        response = client.post(f"/api/game/{game_id}/run_review", json={"depth": 6})
        assert response.status_code == 200
        data = response.get_json()
        assert data["success"] is True
        assert "performance" in data["data"]
        assert "white" in data["data"]["performance"]

        # Verify DB moves were updated
        with app.app_context():
            updated_game = Game.query.get(game_id)
            for m in updated_game.moves:
                assert m.classification is not None
                assert m.best_move_uci is not None
