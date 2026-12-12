"""
Tests for Chess.com ID Integration During User Signup & Synchronization
"""

from unittest.mock import patch, MagicMock
import pytest
from app.models import Game, Move, User
from tests.conftest import register_user, login_user


SAMPLE_PGN = """[Event "Live Chess"]
[Site "Chess.com"]
[Date "2026.11.01"]
[Round "-"]
[White "magnuscarlsen"]
[Black "hikaru"]
[Result "1-0"]
[TimeControl "180+2"]
[Link "https://www.chess.com/game/live/10000001"]

1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 1-0"""

SAMPLE_PGN_2 = """[Event "Live Chess"]
[Site "Chess.com"]
[Date "2026.11.02"]
[Round "-"]
[White "hikaru"]
[Black "magnuscarlsen"]
[Result "0-1"]
[TimeControl "300"]
[Link "https://www.chess.com/game/live/10000002"]

1. d4 d5 2. c4 c6 3. Nf3 Nf6 4. Nc3 e6 0-1"""


class TestChesscomSignupIntegration:
    def test_signup_with_chesscom_username(self, client, db):
        response = client.post("/auth/register", data={
            "username": "grandmaster",
            "email": "gm@example.com",
            "chess_com_username": "magnuscarlsen",
            "password": "SecurePassword123",
            "confirm_password": "SecurePassword123",
        }, follow_redirects=False)

        assert response.status_code == 302
        assert response.headers["Location"].endswith("/auth/import-games")

        user = User.query.filter_by(username="grandmaster").first()
        assert user is not None
        assert user.chess_com_username == "magnuscarlsen"

    def test_signup_without_chesscom_username_skips_cleanly(self, client, db):
        response = client.post("/auth/register", data={
            "username": "casualplayer",
            "email": "casual@example.com",
            "chess_com_username": "",
            "password": "SecurePassword123",
            "confirm_password": "SecurePassword123",
        }, follow_redirects=False)

        assert response.status_code == 302
        assert response.headers["Location"].endswith("/auth/login")

        user = User.query.filter_by(username="casualplayer").first()
        assert user is not None
        assert user.chess_com_username is None

    def test_import_games_page_requires_auth(self, client):
        response = client.get("/auth/import-games")
        assert response.status_code == 302
        assert "login" in response.headers["Location"]

    def test_import_games_page_renders_for_logged_in_user(self, client, db):
        client.post("/auth/register", data={
            "username": "playerone",
            "email": "p1@example.com",
            "chess_com_username": "hikaru",
            "password": "SecurePassword123",
            "confirm_password": "SecurePassword123",
        }, follow_redirects=True)

        response = client.get("/auth/import-games")
        assert response.status_code == 200
        assert b"Welcome to Chess Analyzer!" in response.data
        assert b"hikaru" in response.data


class TestChesscomSyncAndStats:
    @pytest.fixture
    def authenticated_user(self, client, db):
        user = User(username="analyst", email="analyst@example.com", chess_com_username="magnuscarlsen")
        user.set_password("SecurePassword123")
        db.session.add(user)
        db.session.commit()

        login_user(client, username="analyst", password="SecurePassword123")
        return user

    @patch("app.services.chesscom_service.requests.get")
    def test_sync_games_fetches_and_persists(self, mock_get, client, db, authenticated_user):
        def side_effect(url, **kwargs):
            mock_resp = MagicMock()
            mock_resp.ok = True
            mock_resp.status_code = 200

            if "/player/magnuscarlsen/games/archives" in url:
                mock_resp.json.return_value = {
                    "archives": ["https://api.chess.com/pub/player/magnuscarlsen/games/2026/11"]
                }
            elif "/games/2026/11" in url:
                mock_resp.json.return_value = {
                    "games": [
                        {
                            "url": "https://www.chess.com/game/live/10000001",
                            "pgn": SAMPLE_PGN,
                            "time_control": "180+2",
                            "time_class": "blitz",
                            "rated": True,
                            "white": {"username": "magnuscarlsen", "result": "win", "rating": 2850},
                            "black": {"username": "hikaru", "result": "resigned", "rating": 2820},
                        },
                        {
                            "url": "https://www.chess.com/game/live/10000002",
                            "pgn": SAMPLE_PGN_2,
                            "time_control": "300",
                            "time_class": "rapid",
                            "rated": True,
                            "white": {"username": "hikaru", "result": "resigned", "rating": 2820},
                            "black": {"username": "magnuscarlsen", "result": "win", "rating": 2850},
                        },
                    ]
                }
            elif "/player/magnuscarlsen" in url:
                mock_resp.json.return_value = {
                    "username": "magnuscarlsen",
                    "name": "Magnus Carlsen",
                    "url": "https://www.chess.com/member/magnuscarlsen",
                }
            return mock_resp

        mock_get.side_effect = side_effect

        response = client.post("/api/chesscom/sync", json={})
        assert response.status_code == 200
        data = response.get_json()["data"]
        assert data["imported"] == 2
        assert data["skipped"] == 0

        # Verify games in DB
        games = Game.query.filter_by(user_id=authenticated_user.id).all()
        assert len(games) == 2

        g1 = Game.query.filter_by(game_url="https://www.chess.com/game/live/10000001").first()
        assert g1 is not None
        assert g1.owner_side == "white"
        assert g1.result == "1-0"
        assert g1.time_control == "180+2"
        assert g1.moves.count() > 0

        g2 = Game.query.filter_by(game_url="https://www.chess.com/game/live/10000002").first()
        assert g2 is not None
        assert g2.owner_side == "black"
        assert g2.result == "0-1"

    @patch("app.services.chesscom_service.requests.get")
    def test_sync_deduplication(self, mock_get, client, db, authenticated_user):
        def side_effect(url, **kwargs):
            mock_resp = MagicMock()
            mock_resp.ok = True
            mock_resp.status_code = 200

            if "/player/magnuscarlsen/games/archives" in url:
                mock_resp.json.return_value = {
                    "archives": ["https://api.chess.com/pub/player/magnuscarlsen/games/2026/11"]
                }
            elif "/games/2026/11" in url:
                mock_resp.json.return_value = {
                    "games": [
                        {
                            "url": "https://www.chess.com/game/live/10000001",
                            "pgn": SAMPLE_PGN,
                            "time_control": "180+2",
                            "white": {"username": "magnuscarlsen", "result": "win"},
                            "black": {"username": "hikaru", "result": "resigned"},
                        }
                    ]
                }
            elif "/player/magnuscarlsen" in url:
                mock_resp.json.return_value = {
                    "username": "magnuscarlsen",
                }
            return mock_resp

        mock_get.side_effect = side_effect

        # First sync
        r1 = client.post("/api/chesscom/sync", json={})
        assert r1.status_code == 200
        assert r1.get_json()["data"]["imported"] == 1

        # Second sync with same games
        r2 = client.post("/api/chesscom/sync", json={})
        assert r2.status_code == 200
        assert r2.get_json()["data"]["imported"] == 0
        assert r2.get_json()["data"]["skipped"] == 1

        # Ensure no duplicates created in DB
        games = Game.query.filter_by(user_id=authenticated_user.id).all()
        assert len(games) == 1

    def test_chesscom_stats_calculation(self, client, db, authenticated_user):
        # Insert a white win and black loss
        g1 = Game(
            user_id=authenticated_user.id,
            site="Chess.com",
            white="magnuscarlsen",
            black="opponent1",
            owner_side="white",
            result="1-0",
            game_url="https://chess.com/game/1",
        )
        g2 = Game(
            user_id=authenticated_user.id,
            site="Chess.com",
            white="opponent2",
            black="magnuscarlsen",
            owner_side="black",
            result="1-0", # black lost
            game_url="https://chess.com/game/2",
        )
        db.session.add_all([g1, g2])
        db.session.commit()

        response = client.get("/api/chesscom/stats")
        assert response.status_code == 200
        stats = response.get_json()["data"]

        assert stats["total_imported"] == 2
        assert stats["white_games"] == 1
        assert stats["black_games"] == 1
        assert stats["wins"] == 1
        assert stats["losses"] == 1
        assert stats["draws"] == 0
        assert stats["win_percentage"] == 50.0
        assert len(stats["recent_activity"]) == 2

    def test_update_chesscom_username_endpoint(self, client, db, authenticated_user):
        response = client.put("/api/chesscom/username", json={"username": "newhandle123"})
        assert response.status_code == 200
        data = response.get_json()["data"]
        assert data["chess_com_username"] == "newhandle123"

        refreshed = db.session.get(User, authenticated_user.id)
        assert refreshed.chess_com_username == "newhandle123"

    def test_dashboard_renders_recent_games_container_and_no_top_right_analyze(self, client, db, authenticated_user):
        dash_resp = client.get("/dashboard")
        assert dash_resp.status_code == 200
        # Verify the top right "New Analysis" button was removed as requested
        assert b"New Analysis" not in dash_resp.data

        # Recent Chess.com games container was intentionally moved to /games
        games_resp = client.get("/games")
        assert games_resp.status_code == 200
        assert b"New Analysis" not in games_resp.data
        assert b"ccRecentGamesList" in games_resp.data

    def test_game_performance_report_for_unanalyzed_game(self, client, db, authenticated_user):
        game = Game(
            user_id=authenticated_user.id,
            white="magnuscarlsen",
            black="hikaru",
            owner_side="white",
            result="1-0",
        )
        db.session.add(game)
        db.session.flush()
        db.session.add(Move(
            game_id=game.id,
            ply_number=1,
            move_san="f3",
            move_uci="f2f3",
            fen_before="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            fen_after="rnbqkbnr/pppppppp/8/8/8/5P2/PPPPP1PP/RNBQKBNR b KQkq - 0 1",
        ))
        db.session.commit()

        resp = client.get(f"/api/game/{game.id}/performance_report")
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["game_info"]["is_analyzed"] is False
        assert data["performance"]["white"]["accuracy"] is None
        # Verify tactics score is None when no moves are analyzed (not fake 100%)
        assert data["performance"]["white"]["skills"]["tactics"] is None

    def test_run_game_review_endpoint(self, client, db, authenticated_user):
        import chess

        game = Game(
            user_id=authenticated_user.id,
            white="magnuscarlsen",
            black="hikaru",
            owner_side="white",
            result="1-0",
        )
        db.session.add(game)
        db.session.flush()

        # 1. e4 e5 2. h3 -> ply 3 (h3) is non-book so White has a counted move
        board = chess.Board()
        for idx, san in enumerate(("e4", "e5", "h3"), start=1):
            fen_before = board.fen()
            move = board.push_san(san)
            db.session.add(Move(
                game_id=game.id,
                ply_number=idx,
                move_san=san,
                move_uci=move.uci(),
                fen_before=fen_before,
                fen_after=board.fen(),
            ))
        db.session.commit()

        resp = client.post(f"/api/game/{game.id}/run_review", json={"depth": 6})
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["game_info"]["is_analyzed"] is True
        assert data["performance"]["white"]["accuracy"] is not None

        # Verify DB moves were updated
        m = Move.query.filter_by(game_id=game.id, ply_number=3).first()
        assert m.classification is not None

    def test_batch_analyze_chesscom_endpoint(self, client, db, authenticated_user):
        game = Game(
            user_id=authenticated_user.id,
            white="magnuscarlsen",
            black="hikaru",
            owner_side="white",
            result="1-0",
            site="Chess.com",
        )
        db.session.add(game)
        db.session.flush()
        db.session.add(Move(
            game_id=game.id,
            ply_number=1,
            move_san="f3",
            move_uci="f2f3",
            fen_before="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            fen_after="rnbqkbnr/pppppppp/8/8/8/5P2/PPPPP1PP/RNBQKBNR b KQkq - 0 1",
        ))
        db.session.commit()

        resp = client.post("/api/chesscom/analyze_recent", json={"limit": 1, "depth": 6})
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["analyzed_games"] == 1

