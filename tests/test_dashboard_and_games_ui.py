"""Regression tests for Minimal Dashboard & Games Page Separation."""

from __future__ import annotations

from app.models import User


def _login_test_user(client, db, username="uitestuser", chesscom="magnuscarlsen"):
    user = User(
        username=username,
        email=f"{username}@example.com",
        chess_com_username=chesscom,
    )
    user.set_password("SecurePassword123")
    db.session.add(user)
    db.session.commit()

    resp = client.post(
        "/auth/login",
        data={"username": username, "password": "SecurePassword123"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    return user


def test_dashboard_and_games_require_auth(client):
    assert client.get("/dashboard").status_code == 302
    assert client.get("/games").status_code == 302


def test_minimal_dashboard_excludes_games_lists_and_sync(client, db):
    _login_test_user(client, db)
    resp = client.get("/dashboard")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    # Required analytics sections present
    assert "Player Accuracy Dashboard" in html
    assert "Games Analyzed" in html
    assert "Average Accuracy" in html
    assert "Best Accuracy" in html
    assert "Total Blunders" in html
    assert "Total Mistakes" in html
    assert "Total Inaccuracies" in html
    assert "Accuracy Trend Over Time" in html
    assert "Performance by Phase" in html
    assert "Move Classification Distribution" in html
    assert "White vs Black Performance" in html
    assert "Empirical Improvement Insights" in html

    # Removed game management / Chess.com / AI pattern summary sections absent
    assert "AI Cross-Game Pattern Summary" not in html
    assert 'id="btnFetchAiPatterns"' not in html
    assert "Chess.com Synchronization" not in html
    assert "Recent Chess.com Matches" not in html
    assert "Saved &amp; Analyzed Games History" not in html
    assert "Saved & Analyzed Games History" not in html
    assert 'id="analyzedGamesTable"' not in html
    assert 'id="ccRecentGamesList"' not in html
    assert 'id="chesscomIntegrationCard"' not in html
    assert 'id="filterOpeningInput"' not in html
    assert "Favorite Positions" not in html
    assert "Analysis Preferences" not in html


def test_games_page_contains_sync_and_both_tabs(client, db):
    _login_test_user(client, db)
    resp = client.get("/games")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert "Manage your imported games, analyze new matches and revisit previous analysis." in html
    assert "Chess.com Synchronization" in html
    assert "magnuscarlsen" in html
    assert "Chess.com Games" in html
    assert "Saved &amp; Analyzed Games" in html
    assert 'id="ccRecentGamesList"' in html
    assert 'id="analyzedGamesTable"' in html
    assert 'id="changeChesscomModal"' in html

    # Navbar order: Analysis Board | Dashboard | Games
    nav_html = html.split("<nav")[1].split("</nav>")[0]
    idx_analysis = nav_html.index("Analysis Board")
    idx_dashboard = nav_html.index("Dashboard")
    idx_games = nav_html.index("Games")
    assert idx_analysis < idx_dashboard < idx_games


def test_analysis_board_eval_chart_has_constrained_container(client, db):
    _login_test_user(client, db, username="analysistest", chesscom=None)
    resp = client.get("/analysis")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert '<div class="eval-chart-container">' in html
    assert '<canvas id="evalChart"></canvas>' in html
    assert "Import from Chess.com" not in html
    assert 'id="btnFetchChesscomGames"' not in html
    assert "js/chesscom.js" not in html


def test_global_theme_init_present_across_pages(client, db):
    _login_test_user(client, db, username="themetest", chesscom=None)
    for path in ("/dashboard", "/games", "/analysis"):
        resp = client.get(path)
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert 'var STORAGE_KEY = "chesslab_theme";' in html
        assert 'document.documentElement.setAttribute("data-bs-theme", active);' in html
        assert 'id="themeToggleBtn"' in html
        assert "js/theme.js" in html
