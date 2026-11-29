"""
Tests for the AI commentary/pattern-summary service (Gemini-backed).

The Gemini client is mocked (via unittest.mock) so tests are deterministic
and don't require a real GEMINI_API_KEY or network access -- this mirrors
how the Chess.com service tests mock `requests`. What IS tested for real,
without mocking, is the deterministic stats-aggregation logic
(compute_single_game_stats / compute_pattern_stats), since that logic must
be correct independent of any LLM: it's the "ground truth" the narrative is
built from.
"""

from unittest.mock import MagicMock, patch

import pytest

from app.services import ai_commentary_service as ai_service
from app.services.ai_commentary_service import AIUnavailableError


def _move(ply, san, classification=None, eval_cp=None, eval_mate=None, best_move_san=None):
    return {
        "ply_number": ply, "move_san": san, "classification": classification,
        "eval_cp": eval_cp, "eval_mate": eval_mate, "best_move_san": best_move_san,
    }


SAMPLE_GAME_MOVES = [
    _move(1, "e4", "Best", eval_cp=30),
    _move(2, "e5", "Best", eval_cp=25),
    _move(3, "Nf3", "Best", eval_cp=35),
    _move(4, "Nc6", "Book Move", eval_cp=30),
    _move(5, "Bb5", "Best", eval_cp=40),
    _move(6, "a6", "Inaccuracy", eval_cp=10, best_move_san="Nf6"),
    _move(7, "Bxc6", "Good", eval_cp=45),
    _move(8, "dxc6", "Best", eval_cp=40),
    # A "blunder" deep in the middlegame (ply 25) and one in the endgame (ply 45)
    _move(25, "Qd2??", "Blunder", eval_cp=-300, best_move_san="Qd1"),
    _move(45, "Kf3??", "Blunder", eval_cp=-450, best_move_san="Kg2"),
]


class TestStatsAggregation:
    """These test the deterministic aggregation logic directly -- no mocking needed."""

    def test_compute_single_game_stats_filters_by_side(self):
        stats = ai_service.compute_single_game_stats(SAMPLE_GAME_MOVES, "white")
        # White plies are odd-numbered: 1,3,5,7,25,45 -> 6 moves
        # Classifications: ply1=Best, ply3=Best, ply5=Best, ply7=Good, ply25=Blunder, ply45=Blunder
        assert stats["total_moves_played"] == 6
        assert stats["classification_counts"]["Best"] == 3
        assert stats["classification_counts"]["Good"] == 1
        assert stats["classification_counts"]["Blunder"] == 2

    def test_compute_single_game_stats_black_side(self):
        stats = ai_service.compute_single_game_stats(SAMPLE_GAME_MOVES, "black")
        # Black plies are even-numbered: 2,4,6,8 -> 4 moves
        assert stats["total_moves_played"] == 4
        assert stats["classification_counts"]["Inaccuracy"] == 1

    def test_phase_breakdown_buckets_correctly(self):
        stats = ai_service.compute_single_game_stats(SAMPLE_GAME_MOVES, "white")
        # ply 1,3,5,7 -> opening; ply 25 -> middlegame; ply 45 -> endgame
        assert stats["phase_breakdown"]["opening"]["Best"] == 3
        assert stats["phase_breakdown"]["opening"]["Good"] == 1
        assert stats["phase_breakdown"]["middlegame"]["Blunder"] == 1
        assert stats["phase_breakdown"]["endgame"]["Blunder"] == 1

    def test_worst_moments_prioritizes_blunders_first(self):
        stats = ai_service.compute_single_game_stats(SAMPLE_GAME_MOVES, "white")
        assert stats["worst_moments"][0]["classification"] == "Blunder"
        assert len(stats["worst_moments"]) == 2  # only 2 negative-classified white moves

    def test_ai_commentary_recognizes_missed_wins(self):
        assert "Missed win" in ai_service.NEGATIVE_CLASSIFICATIONS
        assert ai_service._severity_rank("Missed win") == 2
        moves = [
            _move(1, "e4", "Best", eval_cp=30),
            _move(2, "e5", "Best", eval_cp=25),
            _move(3, "Qh5", "Missed win", eval_cp=0, best_move_san="Nf3"),
            _move(4, "Nc6", "Best", eval_cp=0),
            _move(5, "Bc4", "Inaccuracy", eval_cp=-50, best_move_san="Nf3"),
        ]
        stats = ai_service.compute_single_game_stats(moves, "white")
        # White has 2 negative moves: Missed win (rank 2) and Inaccuracy (rank 3)
        assert len(stats["worst_moments"]) == 2
        assert stats["worst_moments"][0]["classification"] == "Missed win"
        assert stats["worst_moments"][1]["classification"] == "Inaccuracy"

    def test_empty_moves_raises_on_summarize(self):
        with pytest.raises(ValueError):
            ai_service.summarize_single_game([], player_side="white")

    def test_compute_pattern_stats_aggregates_across_games(self):
        games = [
            {"player_side": "white", "moves": SAMPLE_GAME_MOVES},
            {"player_side": "white", "moves": SAMPLE_GAME_MOVES},
        ]
        stats = ai_service.compute_pattern_stats(games)
        assert stats["games_analyzed"] == 2
        assert stats["classification_counts"]["Blunder"] == 4  # 2 blunders x 2 games
        assert stats["worst_phase"] in ("middlegame", "endgame")

    def test_compute_pattern_stats_skips_unreviewed_games(self):
        unreviewed_game = {"player_side": "white", "moves": [_move(1, "e4"), _move(3, "Nf3")]}
        games = [{"player_side": "white", "moves": SAMPLE_GAME_MOVES}, unreviewed_game]
        stats = ai_service.compute_pattern_stats(games)
        assert stats["games_analyzed"] == 1  # the unreviewed game is skipped

    def test_pattern_summary_raises_with_no_reviewed_games(self):
        with pytest.raises(ValueError):
            ai_service.summarize_patterns([{"player_side": "white", "moves": []}])


class TestAIUnavailability:
    def test_missing_api_key_raises_clean_error(self, monkeypatch):
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        ai_service._client = None  # reset singleton between tests
        with pytest.raises(AIUnavailableError, match="not configured"):
            ai_service.summarize_single_game(SAMPLE_GAME_MOVES, player_side="white")


class TestMockedNarrativeGeneration:
    def _mock_gemini_response(self, text="This is a mocked coaching narrative."):
        mock_response = MagicMock()
        mock_response.text = text
        return mock_response

    def test_summarize_single_game_with_mocked_client(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
        ai_service._client = None  # force re-construction with the patched key
        ai_service._configured_model = ai_service.DEFAULT_MODEL

        with patch("google.genai.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.models.generate_content.return_value = self._mock_gemini_response()
            mock_client_cls.return_value = mock_client

            result = ai_service.summarize_single_game(SAMPLE_GAME_MOVES, player_side="white")

            assert result["summary"] == "This is a mocked coaching narrative."
            assert result["stats"]["total_moves_played"] == 6
            mock_client.models.generate_content.assert_called_once()
            call_kwargs = mock_client.models.generate_content.call_args.kwargs
            assert call_kwargs["model"] == "gemini-2.0-flash"
            assert "Blunder" in call_kwargs["contents"]

        ai_service._client = None  # reset for other tests

    def test_comment_on_move_with_mocked_client(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
        ai_service._client = None

        with patch("google.genai.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.models.generate_content.return_value = self._mock_gemini_response(
                "Qd2 blunders the queen due to a pin on the d-file."
            )
            mock_client_cls.return_value = mock_client

            move_data = {
                "ply_number": 25,
                "move_san": "Qd2",
                "classification": "Blunder",
                "eval_cp_before": 0,
                "eval_cp_after": -300,
                "best_move_san": "Qd1",
            }
            result = ai_service.comment_on_move(move_data)

            assert result["comment"] == "Qd2 blunders the queen due to a pin on the d-file."
            assert result["move_san"] == "Qd2"
            assert result["classification"] == "Blunder"
            assert result["best_move_san"] == "Qd1"

        ai_service._client = None

    def test_summarize_patterns_with_mocked_client(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
        ai_service._client = None

        with patch("google.genai.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.models.generate_content.return_value = self._mock_gemini_response(
                "You tend to blunder in time-pressure middlegame positions."
            )
            mock_client_cls.return_value = mock_client

            games = [{"player_side": "white", "moves": SAMPLE_GAME_MOVES}]
            result = ai_service.summarize_patterns(games)

            assert "blunder" in result["summary"].lower()
            assert result["stats"]["games_analyzed"] == 1

        ai_service._client = None

    def test_api_failure_wrapped_as_ai_unavailable_error(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
        ai_service._client = None

        with patch("google.genai.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.models.generate_content.side_effect = RuntimeError("connection reset")
            mock_client_cls.return_value = mock_client

            with pytest.raises(AIUnavailableError, match="Could not reach"):
                ai_service.summarize_single_game(SAMPLE_GAME_MOVES, player_side="white")

        ai_service._client = None

    def test_empty_response_raises_ai_unavailable_error(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
        ai_service._client = None

        with patch("google.genai.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.models.generate_content.return_value = self._mock_gemini_response("")
            mock_client_cls.return_value = mock_client

            with pytest.raises(AIUnavailableError, match="empty response"):
                ai_service.summarize_single_game(SAMPLE_GAME_MOVES, player_side="white")

        ai_service._client = None
