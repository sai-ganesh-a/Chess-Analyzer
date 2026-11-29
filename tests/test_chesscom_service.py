"""
Tests for the Chess.com integration service.

Chess.com's public API is mocked with the `responses` library rather than
hit live, both so tests are deterministic/offline and because this sandbox's
network egress is restricted to a small allowlist that does not include
api.chess.com. The mocked payloads mirror Chess.com's documented public API
response shapes.
"""

import responses

from app.services import chesscom_service
from app.services.chesscom_service import ChessComError


SAMPLE_ARCHIVE_GAME = {
    "url": "https://www.chess.com/game/live/12345",
    "pgn": '[Event "Live Chess"]\n[White "testplayer"]\n[Black "opponent1"]\n[Result "1-0"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bb5 1-0',
    "end_time": 1735689600,
    "time_class": "blitz",
    "rules": "chess",
    "rated": True,
    "white": {"username": "testplayer", "rating": 1500, "result": "win"},
    "black": {"username": "opponent1", "rating": 1490, "result": "checkmated"},
}


class TestFetchPlayerProfile:
    @responses.activate
    def test_fetch_profile_success(self):
        responses.add(
            responses.GET,
            "https://api.chess.com/pub/player/testplayer",
            json={"username": "testplayer", "name": "Test Player", "avatar": "http://example.com/a.png",
                  "country": "https://api.chess.com/pub/country/US", "followers": 12,
                  "joined": 1600000000, "url": "https://www.chess.com/member/testplayer"},
            status=200,
        )
        profile = chesscom_service.fetch_player_profile("testplayer")
        assert profile["username"] == "testplayer"
        assert profile["followers"] == 12

    @responses.activate
    def test_fetch_profile_not_found(self):
        responses.add(
            responses.GET,
            "https://api.chess.com/pub/player/doesnotexist",
            json={"message": "not found"}, status=404,
        )
        try:
            chesscom_service.fetch_player_profile("doesnotexist")
            assert False, "expected ChessComError"
        except ChessComError as exc:
            assert "could not be found" in str(exc)

    def test_fetch_profile_requires_username(self):
        try:
            chesscom_service.fetch_player_profile("   ")
            assert False, "expected ChessComError"
        except ChessComError as exc:
            assert "required" in str(exc)


class TestFetchRecentGames:
    @responses.activate
    def test_fetch_recent_games_success(self):
        responses.add(
            responses.GET,
            "https://api.chess.com/pub/player/testplayer/games/archives",
            json={"archives": [
                "https://api.chess.com/pub/player/testplayer/games/2025/11",
                "https://api.chess.com/pub/player/testplayer/games/2025/12",
            ]},
            status=200,
        )
        responses.add(
            responses.GET,
            "https://api.chess.com/pub/player/testplayer/games/2025/12",
            json={"games": [SAMPLE_ARCHIVE_GAME]},
            status=200,
        )
        responses.add(
            responses.GET,
            "https://api.chess.com/pub/player/testplayer/games/2025/11",
            json={"games": []},
            status=200,
        )

        games = chesscom_service.fetch_recent_games("testplayer", limit=5)
        assert len(games) == 1
        assert games[0]["white"]["username"] == "testplayer"
        assert games[0]["perspective_side"] == "white"
        assert games[0]["outcome_summary"] == "Won"
        assert "1. e4 e5" in games[0]["pgn"]

    @responses.activate
    def test_fetch_recent_games_walks_back_to_earlier_archive(self):
        responses.add(
            responses.GET,
            "https://api.chess.com/pub/player/testplayer/games/archives",
            json={"archives": [
                "https://api.chess.com/pub/player/testplayer/games/2025/11",
                "https://api.chess.com/pub/player/testplayer/games/2025/12",
            ]},
            status=200,
        )
        responses.add(
            responses.GET,
            "https://api.chess.com/pub/player/testplayer/games/2025/12",
            json={"games": []},  # empty most recent month
            status=200,
        )
        responses.add(
            responses.GET,
            "https://api.chess.com/pub/player/testplayer/games/2025/11",
            json={"games": [SAMPLE_ARCHIVE_GAME]},
            status=200,
        )

        games = chesscom_service.fetch_recent_games("testplayer", limit=5)
        assert len(games) == 1

    @responses.activate
    def test_fetch_recent_games_no_archives(self):
        responses.add(
            responses.GET,
            "https://api.chess.com/pub/player/testplayer/games/archives",
            json={"archives": []}, status=200,
        )
        try:
            chesscom_service.fetch_recent_games("testplayer")
            assert False, "expected ChessComError"
        except ChessComError as exc:
            assert "no public games" in str(exc)

    @responses.activate
    def test_perspective_side_black(self):
        game_as_black = dict(SAMPLE_ARCHIVE_GAME)
        game_as_black["white"] = {"username": "opponent1", "rating": 1490, "result": "checkmated"}
        game_as_black["black"] = {"username": "testplayer", "rating": 1500, "result": "win"}

        responses.add(
            responses.GET,
            "https://api.chess.com/pub/player/testplayer/games/archives",
            json={"archives": ["https://api.chess.com/pub/player/testplayer/games/2025/12"]},
            status=200,
        )
        responses.add(
            responses.GET,
            "https://api.chess.com/pub/player/testplayer/games/2025/12",
            json={"games": [game_as_black]}, status=200,
        )

        games = chesscom_service.fetch_recent_games("testplayer", limit=5)
        assert games[0]["perspective_side"] == "black"
        assert games[0]["outcome_summary"] == "Won"
