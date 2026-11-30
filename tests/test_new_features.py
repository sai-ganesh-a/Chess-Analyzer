"""
Integration and security tests for the newly added features:
- Game Performance Report (/report/<id> and /api/game/<id>/performance_report)
- Live Report (/api/analyze_game_report)
- Player Dashboard Stats (/api/dashboard/stats)
- Blunder Explanation API (/api/blunder_explanation)
- Access controls and cross-user data isolation
"""
import pytest
from app.models import db, User, Game, Move
from tests.conftest import register_user, login_user

@pytest.fixture
def two_users_with_games(app):
    with app.app_context():
        u1 = User(username="alice", email="alice@test.com")
        u1.set_password("SecurePass123")
        u2 = User(username="bob", email="bob@test.com")
        u2.set_password("SecurePass123")
        db.session.add_all([u1, u2])
        db.session.flush()

        # Alice's game
        g1 = Game(
            user_id=u1.id,
            white="alice",
            black="Opponent",
            result="1-0",
            owner_side="white",
            eco_code="C50",
            opening_name="Italian Game",
            pgn_raw="1. e4 e5"
        )
        db.session.add(g1)
        db.session.flush()

        m1 = Move(game_id=g1.id, ply_number=1, move_uci="e2e4", move_san="e4", eval_cp=20, classification="Book Move", fen_before="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", fen_after="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1")
        m2 = Move(game_id=g1.id, ply_number=2, move_uci="e7e5", move_san="e5", eval_cp=15, classification="Book Move", fen_before="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1", fen_after="rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 2")
        m2b = Move(game_id=g1.id, ply_number=3, move_uci="g1f3", move_san="Nf3", eval_cp_before=15, eval_cp=20, classification="Best", fen_before="rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 2", fen_after="rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2")
        db.session.add_all([m1, m2, m2b])

        # Bob's game
        g2 = Game(
            user_id=u2.id,
            white="bob",
            black="Opponent",
            result="0-1",
            owner_side="white",
            eco_code="B20",
            opening_name="Sicilian Defense",
            pgn_raw="1. e4 c5"
        )
        db.session.add(g2)
        db.session.flush()

        m3 = Move(game_id=g2.id, ply_number=1, move_uci="e2e4", move_san="e4", eval_cp=20, classification="Book Move", fen_before="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", fen_after="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1")
        db.session.add(m3)

        db.session.commit()
        return {"alice_id": u1.id, "bob_id": u2.id, "alice_game_id": g1.id, "bob_game_id": g2.id}

def test_game_performance_report_route_access(client, two_users_with_games):
    alice_game_id = two_users_with_games["alice_game_id"]
    bob_game_id = two_users_with_games["bob_game_id"]

    # Anonymous user should be redirected to login
    resp = client.get(f"/report/{alice_game_id}")
    assert resp.status_code == 302
    assert "/auth/login" in resp.headers["Location"]

    # Login as Alice
    login_user(client, username="alice", password="SecurePass123")

    # Alice accesses her own game report
    resp_alice = client.get(f"/report/{alice_game_id}")
    assert resp_alice.status_code == 200
    assert b"Performance Report" in resp_alice.data
    assert b"Italian Game" in resp_alice.data

    # Alice attempts to access Bob's game report -> 403 Forbidden
    resp_forbidden = client.get(f"/report/{bob_game_id}")
    assert resp_forbidden.status_code == 403

def test_api_game_performance_report(client, two_users_with_games):
    alice_game_id = two_users_with_games["alice_game_id"]
    bob_game_id = two_users_with_games["bob_game_id"]

    login_user(client, username="alice", password="SecurePass123")

    # Access own report via API
    resp = client.get(f"/api/game/{alice_game_id}/performance_report")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert "game_info" in data["data"]
    assert data["data"]["game_info"]["white"] == "alice"
    assert "accuracy" in data["data"]["performance"]["white"]

    # Access Bob's report via API -> 403
    resp_bob = client.get(f"/api/game/{bob_game_id}/performance_report")
    assert resp_bob.status_code == 403
    assert resp_bob.get_json()["success"] is False

    # Access non-existent game -> 404
    resp_404 = client.get("/api/game/99999/performance_report")
    assert resp_404.status_code == 404

def test_api_live_game_report(client):
    register_user(client, username="liveuser", email="live@test.com", password="SecurePass123")
    login_user(client, username="liveuser", password="SecurePass123")

    moves = [
        {"ply_number": 1, "move_san": "e4", "move_uci": "e2e4", "eval_cp": 20, "classification": "Book Move", "fen_before": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "fen_after": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"},
        {"ply_number": 2, "move_san": "e5", "move_uci": "e7e5", "eval_cp": 20, "classification": "Book Move", "fen_before": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1", "fen_after": "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 2"}
    ]

    resp = client.post("/api/analyze_game_report", json={
        "moves": moves,
        "game_info": {
            "white": "liveuser",
            "black": "Opponent",
            "opening_name": "King's Pawn Game"
        },
        "perspective_side": "white"
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert "performance" in data["data"]
    assert data["data"]["performance"]["white"]["accuracy"] is None  # 2-move all-book game -> None

def test_api_dashboard_stats(client, two_users_with_games):
    login_user(client, username="alice", password="SecurePass123")

    resp = client.get("/api/dashboard/stats?range=all")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    stats = data["data"]
    assert stats["summary"]["total_analyzed_games"] == 1
    assert stats["summary"]["average_accuracy"] is not None

def test_api_blunder_explanation(client):
    register_user(client, username="blunderuser", email="blunder@test.com", password="SecurePass123")
    login_user(client, username="blunderuser", password="SecurePass123")

    resp = client.post("/api/blunder_explanation", json={
        "fen_before": "rnbqkbnr/pp1ppppp/8/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2",
        "played_san": "Nf6",
        "played_uci": "g8f6",
        "ply_number": 4,
        "classification": "Blunder",
        "eval_cp_before": 20,
        "eval_cp_after": 250,
        "best_move_san": "d6",
        "best_move_uci": "d7d6",
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    exp = data["data"]
    assert "explanation" in exp
    assert "played_san" in exp
    assert exp["played_san"] == "Nf6"
    assert "pv_moves_san" in exp
    assert "engine_depth" in exp
    assert len(exp["pv_moves_san"]) <= 6

def test_api_blunder_explanation_guest(client):
    """Guest / unauthenticated users can access blunder explanations and explore variations."""
    resp = client.post("/api/blunder_explanation", json={
        "fen_before": "rnbqkbnr/pp1ppppp/8/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2",
        "played_san": "Nf6",
        "played_uci": "g8f6",
        "ply_number": 4,
        "classification": "Blunder",
        "eval_cp_before": 20,
        "eval_cp_after": 250,
        "best_move_san": "d6",
        "best_move_uci": "d7d6",
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert "pv_moves_san" in data["data"]
    assert "engine_depth" in data["data"]

def test_skills_and_missed_win_in_live_report(client):
    """Game performance report includes side-by-side skills calculation and Missed Win support."""
    moves = [
        {"ply_number": 1, "move_san": "e4", "move_uci": "e2e4", "eval_cp": 20, "classification": "Book Move", "fen_before": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "fen_after": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"},
        {"ply_number": 2, "move_san": "e5", "move_uci": "e7e5", "eval_cp": 20, "classification": "Book Move", "fen_before": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1", "fen_after": "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 2"},
        {"ply_number": 3, "move_san": "Qh5", "move_uci": "d1h5", "eval_cp": 350, "classification": "Best", "fen_before": "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 2", "fen_after": "rnbqkbnr/pppp1ppp/8/4p2Q/4P3/8/PPPP1PPP/RNB1KBNR b KQkq - 1 2"},
        {"ply_number": 4, "move_san": "g6", "move_uci": "g7g6", "eval_cp": 50, "classification": "Miss", "fen_before": "rnbqkbnr/pppp1ppp/8/4p2Q/4P3/8/PPPP1PPP/RNB1KBNR b KQkq - 1 2", "fen_after": "rnbqkbnr/pppp1p1p/6p1/4p2Q/4P3/8/PPPP1PPP/RNB1KBNR w KQkq - 0 3"}
    ]

    resp = client.post("/api/analyze_game_report", json={
        "moves": moves,
        "game_info": {
            "white": "Player1",
            "black": "Player2"
        },
        "perspective_side": "white"
    })
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    perf = data["performance"]
    assert "white" in perf and "black" in perf
    assert "skills" in perf["white"]
    assert "skills" in perf["black"]
    w_skills = perf["white"]["skills"]
    assert "tactics" in w_skills
    assert "opening" in w_skills
    assert "endgame" in w_skills
    assert "consistency" in w_skills
    assert "accuracy" in w_skills
    # Check that classifications include "Miss"
    assert "Miss" in perf["black"]["classifications"]
