"""
Unit tests for player_statistics_service functions.
"""
from datetime import datetime, timezone
import pytest
from app.models import db, User, Game, Move
from app.services.player_statistics_service import compute_player_dashboard_data, filter_user_games

@pytest.fixture
def sample_user(app):
    with app.app_context():
        user = User(username="statplayer", email="statplayer@example.com")
        user.set_password("Secret123")
        db.session.add(user)
        db.session.commit()
        return user.id

@pytest.fixture
def populated_games(app, sample_user):
    with app.app_context():
        # Create game 1 (White, Win, Italian Game)
        g1 = Game(
            user_id=sample_user,
            white="statplayer",
            black="Opponent1",
            result="1-0",
            owner_side="white",
            eco_code="C50",
            opening_name="Italian Game",
            pgn_raw="1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. d3 Nf6",
            created_at=datetime(2026, 3, 1, 10, 0, 0, tzinfo=timezone.utc)
        )
        db.session.add(g1)
        db.session.flush()

        # Moves for g1 (accurate game)
        m1_1 = Move(game_id=g1.id, ply_number=1, move_uci="e2e4", move_san="e4", eval_cp=25, classification="Book Move", fen_before="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", fen_after="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1")
        m1_2 = Move(game_id=g1.id, ply_number=2, move_uci="e7e5", move_san="e5", eval_cp=20, classification="Book Move", fen_before="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1", fen_after="rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 2")
        m1_3 = Move(game_id=g1.id, ply_number=3, move_uci="g1f3", move_san="Nf3", eval_cp=30, classification="Best", fen_before="rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 2", fen_after="rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2")
        m1_4 = Move(game_id=g1.id, ply_number=4, move_uci="b8c6", move_san="Nc6", eval_cp=25, classification="Best", fen_before="rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2", fen_after="r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3")
        db.session.add_all([m1_1, m1_2, m1_3, m1_4])

        # Create game 2 (Black, Loss, Sicilian Defense with blunder)
        g2 = Game(
            user_id=sample_user,
            white="Opponent2",
            black="statplayer",
            result="1-0",
            owner_side="black",
            eco_code="B20",
            opening_name="Sicilian Defense",
            pgn_raw="1. e4 c5 2. Nf3 d6",
            created_at=datetime(2026, 3, 10, 15, 0, 0, tzinfo=timezone.utc)
        )
        db.session.add(g2)
        db.session.flush()

        m2_1 = Move(game_id=g2.id, ply_number=1, move_uci="e2e4", move_san="e4", eval_cp=25, classification="Book Move", fen_before="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", fen_after="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1")
        m2_2 = Move(game_id=g2.id, ply_number=2, move_uci="c7c5", move_san="c5", eval_cp=20, classification="Best", fen_before="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1", fen_after="rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR w KQkq c6 0 2")
        m2_3 = Move(game_id=g2.id, ply_number=3, move_uci="g1f3", move_san="Nf3", eval_cp=25, classification="Best", fen_before="rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR w KQkq c6 0 2", fen_after="rnbqkbnr/pp1ppppp/8/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2")
        m2_4 = Move(game_id=g2.id, ply_number=4, move_uci="g8f6", move_san="Nf6", eval_cp=250, classification="Blunder", best_move_uci="d7d6", fen_before="rnbqkbnr/pp1ppppp/8/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2", fen_after="rnbqkb1r/pp1ppppp/5n2/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3")
        db.session.add_all([m2_1, m2_2, m2_3, m2_4])

        db.session.commit()
        return sample_user

def test_empty_user_stats(app):
    with app.app_context():
        user = User(username="emptystats", email="empty@example.com")
        user.set_password("Secret123")
        db.session.add(user)
        db.session.commit()

        stats = compute_player_dashboard_data(user.id)
        assert stats["summary"]["total_analyzed_games"] == 0
        assert stats["summary"]["average_accuracy"] is None
        assert stats["summary"]["total_blunders"] == 0
        assert len(stats["recent_games"]) == 0
        assert stats["phase_breakdown"]["opening"]["moves_analyzed"] == 0

def test_populated_user_stats(app, populated_games):
    with app.app_context():
        stats = compute_player_dashboard_data(populated_games)
        assert stats["summary"]["total_analyzed_games"] == 2
        assert stats["summary"]["average_accuracy"] is not None
        assert stats["summary"]["average_accuracy"] > 50.0
        assert stats["summary"]["total_blunders"] == 1
        assert len(stats["recent_games"]) == 2
        assert stats["color_comparison"]["white"]["games"] == 1
        assert stats["color_comparison"]["black"]["games"] == 1

def test_filtering_by_color(app, populated_games):
    with app.app_context():
        # White only filter
        stats_white = compute_player_dashboard_data(populated_games, color="white")
        assert stats_white["summary"]["total_analyzed_games"] == 1
        assert stats_white["summary"]["total_blunders"] == 0

        # Black only filter
        stats_black = compute_player_dashboard_data(populated_games, color="black")
        assert stats_black["summary"]["total_analyzed_games"] == 1
        assert stats_black["summary"]["total_blunders"] == 1

def test_filtering_by_result(app, populated_games):
    with app.app_context():
        # User won as white in g1 (1-0)
        stats_win = compute_player_dashboard_data(populated_games, result="win")
        assert stats_win["summary"]["total_analyzed_games"] == 1

        # User lost as black in g2 (1-0 result means white won, so black lost)
        stats_loss = compute_player_dashboard_data(populated_games, result="loss")
        assert stats_loss["summary"]["total_analyzed_games"] == 1


def test_player_statistics_includes_missed_wins(app, sample_user):
    with app.app_context():
        # Create game with a Missed win
        g = Game(
            user_id=sample_user,
            white="statplayer",
            black="Opponent",
            result="1/2-1/2",
            owner_side="white",
            eco_code="C00",
            opening_name="French Defense",
            pgn_raw="1. e4 e6 2. d4 d5",
            created_at=datetime(2026, 3, 15, 12, 0, 0, tzinfo=timezone.utc),
        )
        db.session.add(g)
        db.session.flush()

        m1 = Move(
            game_id=g.id, ply_number=1, move_uci="e2e4", move_san="e4",
            eval_cp=25, classification="Book Move",
            fen_before="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            fen_after="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
        )
        m2 = Move(
            game_id=g.id, ply_number=2, move_uci="e7e6", move_san="e6",
            eval_cp=20, classification="Book Move",
            fen_before="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
            fen_after="rnbqkbnr/pppp1ppp/4p3/8/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
        )
        m3 = Move(
            game_id=g.id, ply_number=3, move_uci="d2d4", move_san="d4",
            eval_cp=0, classification="Missed win",
            fen_before="rnbqkbnr/pppp1ppp/4p3/8/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
            fen_after="rnbqkbnr/pppp1ppp/4p3/8/3PP3/8/PPP2PPP/RNBQKBNR b KQkq d3 0 2",
        )
        db.session.add_all([m1, m2, m3])
        db.session.commit()

        stats = compute_player_dashboard_data(sample_user)
        assert "Missed win" in stats["classifications"]
        assert stats["classifications"]["Missed win"] >= 1
