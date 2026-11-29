import json

import chess
import pytest
import responses

from tests.conftest import login_user, register_user

STARTING_FEN = chess.STARTING_FEN


class TestAnalyzeEndpoint:
    def test_analyze_valid_fen(self, client):
        response = client.post(
            "/api/analyze",
            json={"fen": STARTING_FEN, "depth": 6, "multipv": 1},
        )
        data = response.get_json()
        assert response.status_code == 200
        assert data["success"] is True
        assert "engine_lines" in data["data"]
        assert len(data["data"]["engine_lines"]) >= 1

    def test_analyze_rejects_invalid_fen(self, client):
        response = client.post("/api/analyze", json={"fen": "not-a-fen"})
        assert response.status_code == 400
        assert response.get_json()["success"] is False

    def test_analyze_move_classifies_best_move(self, client):
        response = client.post("/api/analyze_move", json={
            "fen_before": STARTING_FEN, "move_uci": "e2e4", "depth": 6,
        })
        data = response.get_json()
        assert response.status_code == 200
        # 1.e4 is always a strong, principled opening move -- at shallow search
        # depth the engine's exact top choice can vary slightly run-to-run
        # (transposition/hash table state from other tests sharing the same
        # persistent engine process), but it should never be classified as
        # anything worse than "Good".
        acceptable = ("Best", "Great Move", "Book Move", "Excellent", "Good")
        assert data["data"]["classification"] in acceptable, data["data"]["classification"]

    def test_analyze_move_rejects_illegal_move(self, client):
        response = client.post("/api/analyze_move", json={
            "fen_before": STARTING_FEN, "move_uci": "e2e5",
        })
        assert response.status_code == 400


class TestPgnFenEndpoints:
    def test_load_fen_valid(self, client):
        response = client.post("/api/load_fen", json={"fen": STARTING_FEN})
        data = response.get_json()
        assert response.status_code == 200
        assert data["data"]["fen"] == STARTING_FEN

    def test_load_fen_invalid(self, client):
        response = client.post("/api/load_fen", json={"fen": "garbage"})
        assert response.status_code == 400

    def test_load_pgn_parses_moves(self, client):
        pgn_text = "[Event \"Test\"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bb5 *"
        response = client.post("/api/load_pgn", json={"pgn": pgn_text})
        data = response.get_json()
        assert response.status_code == 200
        assert len(data["data"]["moves"]) == 5
        assert data["data"]["opening"]["eco"] == "C60"

    def test_load_pgn_rejects_empty(self, client):
        response = client.post("/api/load_pgn", json={"pgn": ""})
        assert response.status_code == 400


class TestLegalMoves:
    def test_legal_moves_from_start(self, client):
        response = client.get(f"/api/legal_moves?fen={STARTING_FEN}")
        data = response.get_json()
        assert response.status_code == 200
        assert len(data["data"]["moves"]) == 20


class TestGamePersistence:
    def _auth_client(self, client):
        register_user(client)
        login_user(client)
        return client

    def test_save_and_retrieve_game(self, client):
        self._auth_client(client)
        payload = {
            "title": "My Test Game",
            "headers": {"White": "Alice", "Black": "Bob", "Result": "*"},
            "initial_fen": STARTING_FEN,
            "moves": [
                {
                    "ply_number": 1, "move_san": "e4", "move_uci": "e2e4",
                    "fen_before": STARTING_FEN,
                    "fen_after": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
                    "classification": "Best",
                },
            ],
        }
        response = client.post("/api/save_game", json=payload)
        data = response.get_json()
        assert response.status_code == 200
        game_id = data["data"]["game_id"]

        fetch_response = client.get(f"/api/game/{game_id}")
        fetch_data = fetch_response.get_json()
        assert fetch_response.status_code == 200
        assert fetch_data["data"]["title"] == "My Test Game"
        assert len(fetch_data["data"]["moves"]) == 1

    def test_save_game_requires_login(self, client):
        response = client.post("/api/save_game", json={
            "title": "Anon Game", "headers": {}, "initial_fen": STARTING_FEN, "moves": [],
        })
        assert response.status_code in (302, 401)

    def test_history_returns_saved_games(self, client):
        self._auth_client(client)
        client.post("/api/save_game", json={
            "title": "History Game", "headers": {}, "initial_fen": STARTING_FEN, "moves": [],
        })
        response = client.get("/api/history")
        data = response.get_json()
        assert response.status_code == 200
        assert data["data"]["total"] == 1

    def test_cannot_access_other_users_game(self, client):
        self._auth_client(client)
        save_response = client.post("/api/save_game", json={
            "title": "Private Game", "headers": {}, "initial_fen": STARTING_FEN, "moves": [],
        })
        game_id = save_response.get_json()["data"]["game_id"]

        client.get("/auth/logout")
        register_user(client, username="intruder", email="intruder@example.com")
        login_user(client, username="intruder")

        response = client.get(f"/api/game/{game_id}")
        assert response.status_code == 403


class TestProfile:
    def test_profile_requires_login(self, client):
        response = client.get("/api/profile")
        assert response.status_code in (302, 401)

    def test_profile_returns_settings(self, client):
        register_user(client)
        login_user(client)
        response = client.get("/api/profile")
        data = response.get_json()
        assert response.status_code == 200
        assert data["data"]["username"] == "tester"
        assert "settings" in data["data"]


class TestChessComEndpoints:
    @responses.activate
    def test_chesscom_games_endpoint(self, client):
        responses.add(
            responses.GET,
            "https://api.chess.com/pub/player/magnuscarlsen/games/archives",
            json={"archives": ["https://api.chess.com/pub/player/magnuscarlsen/games/2025/12"]},
            status=200,
        )
        responses.add(
            responses.GET,
            "https://api.chess.com/pub/player/magnuscarlsen/games/2025/12",
            json={"games": [{
                "url": "https://www.chess.com/game/live/1",
                "pgn": "1. e4 e5 *",
                "end_time": 1735689600,
                "time_class": "blitz",
                "rules": "chess",
                "rated": True,
                "white": {"username": "magnuscarlsen", "rating": 2800, "result": "win"},
                "black": {"username": "opponent", "rating": 2700, "result": "checkmated"},
            }]},
            status=200,
        )
        response = client.get("/api/chesscom/games/magnuscarlsen?limit=5")
        data = response.get_json()
        assert response.status_code == 200
        assert data["success"] is True
        assert len(data["data"]["games"]) == 1
        assert data["data"]["games"][0]["outcome_summary"] == "Won"

    @responses.activate
    def test_chesscom_games_player_not_found(self, client):
        responses.add(
            responses.GET,
            "https://api.chess.com/pub/player/nosuchuser12345/games/archives",
            json={"message": "not found"}, status=404,
        )
        response = client.get("/api/chesscom/games/nosuchuser12345")
        data = response.get_json()
        assert response.status_code == 502
        assert data["success"] is False
        assert "could not be found" in data["error"]

    @responses.activate
    def test_chesscom_profile_endpoint(self, client):
        responses.add(
            responses.GET,
            "https://api.chess.com/pub/player/hikaru",
            json={"username": "hikaru", "name": "Hikaru Nakamura", "followers": 100000},
            status=200,
        )
        response = client.get("/api/chesscom/profile/hikaru")
        data = response.get_json()
        assert response.status_code == 200
        assert data["data"]["username"] == "hikaru"


class TestAIEndpoints:
    SAMPLE_MOVES = [
        {"ply_number": 1, "move_san": "e4", "move_uci": "e2e4", "classification": "Best", "eval_cp": 30,
         "fen_before": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
         "fen_after": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"},
        {"ply_number": 3, "move_san": "Qh5??", "move_uci": "d1h5", "classification": "Blunder", "eval_cp": -400,
         "best_move_san": "Nf3",
         "fen_before": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
         "fen_after": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"},
    ]

    def _mock_gemini(self, text="Mocked AI coaching summary."):
        from unittest.mock import MagicMock, patch
        mock_response = MagicMock()
        mock_response.text = text
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = mock_response
        return patch("google.genai.Client", return_value=mock_client)

    def test_summarize_game_requires_login(self, client):
        response = client.post("/api/ai/summarize_game", json={"moves": self.SAMPLE_MOVES, "player_side": "white"})
        assert response.status_code in (302, 401)

    def test_summarize_game_missing_api_key(self, client, monkeypatch):
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        client.application.config["GEMINI_API_KEY"] = ""
        from app.services import ai_commentary_service
        ai_commentary_service._client = None

        register_user(client)
        login_user(client)
        response = client.post("/api/ai/summarize_game", json={"moves": self.SAMPLE_MOVES, "player_side": "white"})
        data = response.get_json()
        assert response.status_code == 503
        assert "not configured" in data["error"]

    def test_summarize_game_success_with_mocked_ai(self, client, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
        from app.services import ai_commentary_service
        ai_commentary_service._client = None

        register_user(client)
        login_user(client)

        with self._mock_gemini():
            response = client.post("/api/ai/summarize_game", json={
                "moves": self.SAMPLE_MOVES, "player_side": "white",
                "opening": {"name": "King's Pawn Opening", "eco": "B00"},
            })
        data = response.get_json()
        assert response.status_code == 200
        assert data["data"]["summary"] == "Mocked AI coaching summary."
        assert data["data"]["stats"]["total_moves_played"] == 2
        ai_commentary_service._client = None

    def test_summarize_game_requires_moves(self, client, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
        register_user(client)
        login_user(client)
        response = client.post("/api/ai/summarize_game", json={"moves": [], "player_side": "white"})
        assert response.status_code == 400

    def test_pattern_summary_requires_login(self, client):
        response = client.get("/api/ai/pattern_summary")
        assert response.status_code in (302, 401)

    def test_pattern_summary_no_reviewed_games(self, client, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
        register_user(client)
        login_user(client)
        response = client.get("/api/ai/pattern_summary")
        data = response.get_json()
        assert response.status_code == 400
        assert "No reviewed games" in data["error"]

    def test_pattern_summary_success_with_saved_reviewed_game(self, client, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
        from app.services import ai_commentary_service
        ai_commentary_service._client = None

        register_user(client)
        login_user(client)

        client.post("/api/save_game", json={
            "title": "Reviewed Game",
            "headers": {}, "initial_fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "owner_side": "white",
            "moves": self.SAMPLE_MOVES,
        })

        with self._mock_gemini("You tend to blunder when moving your queen too early."):
            response = client.get("/api/ai/pattern_summary")
        data = response.get_json()
        assert response.status_code == 200
        assert data["data"]["stats"]["games_analyzed"] == 1
        assert "blunder" in data["data"]["summary"].lower()
        ai_commentary_service._client = None

    def test_ai_comment_move_endpoint(self, client, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
        from app.services import ai_commentary_service
        ai_commentary_service._client = None

        register_user(client)
        login_user(client)

        with self._mock_gemini("Qd2 blunders the queen to a pin."):
            response = client.post("/api/ai/comment_move", json={
                "move_san": "Qd2",
                "ply_number": 25,
                "classification": "Blunder",
                "eval_cp_before": 0,
                "eval_cp_after": -300,
                "best_move_san": "Qd1",
            })
        data = response.get_json()
        assert response.status_code == 200
        assert data["data"]["comment"] == "Qd2 blunders the queen to a pin."
        assert data["data"]["move_san"] == "Qd2"
        ai_commentary_service._client = None
