"""
Chess.com Service
=================

Fetches public game data from Chess.com's official, no-authentication-required
public API (https://api.chess.com/pub/...). This talks only to Chess.com's
documented public endpoints and does not scrape, reproduce, or embed any of
Chess.com's proprietary UI, branding, or client-side code -- it only reads
game data (PGN, results, timestamps) that the platform exposes publicly for
any player who has not set their profile to private.

Reference: https://www.chess.com/news/view/published-data-api
"""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import TYPE_CHECKING

import chess
import requests

from app.extensions import db
from app.models import Game, Move
from app.services import analysis_service, opening_service, pgn_service
from app.services.accuracy_service import calculate_game_accuracies
from app.services.game_performance_service import assign_move_phases

if TYPE_CHECKING:
    from app.models import User

logger = logging.getLogger(__name__)

BASE_URL = "https://api.chess.com/pub"
REQUEST_TIMEOUT_SECONDS = 10
USER_AGENT = "ChessLab-Analysis-App/1.0 (open-source chess analysis tool)"


class ChessComError(RuntimeError):
    """Raised for any Chess.com API failure (not found, network error, etc.)."""


def _get(url: str) -> dict:
    try:
        response = requests.get(
            url,
            timeout=REQUEST_TIMEOUT_SECONDS,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
    except requests.exceptions.RequestException as exc:
        logger.error("Chess.com request failed for %s: %s", url, exc)
        raise ChessComError(
            "Could not reach the Chess.com API. Please check your internet connection and try again."
        ) from exc

    if response.status_code == 404:
        raise ChessComError("That Chess.com username could not be found.")
    if not response.ok:
        raise ChessComError(f"Chess.com API returned an unexpected error (HTTP {response.status_code}).")

    try:
        return response.json()
    except ValueError as exc:
        raise ChessComError("Chess.com API returned an unreadable response.") from exc


def fetch_player_profile(username: str) -> dict:
    """GET /pub/player/{username} -> public profile info (avatar, name, etc.)."""
    username = username.strip().lower()
    if not username:
        raise ChessComError("A Chess.com username is required.")
    data = _get(f"{BASE_URL}/player/{username}")
    return {
        "username": data.get("username", username),
        "name": data.get("name"),
        "avatar": data.get("avatar"),
        "country": data.get("country"),
        "followers": data.get("followers"),
        "joined": data.get("joined"),
        "url": data.get("url"),
        "title": data.get("title"),
    }


def _fetch_archive_urls(username: str) -> list[str]:
    """GET /pub/player/{username}/games/archives -> list of monthly archive URLs."""
    data = _get(f"{BASE_URL}/player/{username}/games/archives")
    return data.get("archives", [])


def fetch_recent_games(username: str, limit: int = 10) -> list[dict]:
    """
    Fetch the player's most recent games (across the most recent monthly
    archives, walking backwards until `limit` games are collected).

    Returns games sorted most-recent-first, each with:
        { end_time, time_class, rules, white, black, result_for(username),
          pgn, url, fen (final position) }
    """
    username_lower = username.strip().lower()
    archive_urls = _fetch_archive_urls(username_lower)
    if not archive_urls:
        raise ChessComError("This player has no public games available.")

    collected: list[dict] = []
    # Walk archives from most recent (last in list) backwards until we have enough games.
    for archive_url in reversed(archive_urls):
        archive_data = _get(archive_url)
        games = archive_data.get("games", [])
        for game in reversed(games):  # most recent game in the month first
            collected.append(_normalize_game(game, username_lower))
            if len(collected) >= limit:
                return collected
        if len(collected) >= limit:
            break

    return collected


def _normalize_game(game: dict, username_lower: str) -> dict:
    white = game.get("white", {})
    black = game.get("black", {})

    is_white = white.get("username", "").lower() == username_lower
    perspective_side = "white" if is_white else "black"
    own_result_code = white.get("result") if is_white else black.get("result")

    return {
        "url": game.get("url"),
        "pgn": game.get("pgn", ""),
        "end_time": game.get("end_time"),
        "time_class": game.get("time_class", "unknown"),
        "time_control": game.get("time_control"),
        "rules": game.get("rules", "chess"),
        "rated": game.get("rated", False),
        "white": {
            "username": white.get("username"),
            "rating": white.get("rating"),
            "result": white.get("result"),
        },
        "black": {
            "username": black.get("username"),
            "rating": black.get("rating"),
            "result": black.get("result"),
        },
        "perspective_side": perspective_side,
        "outcome_summary": _describe_result(own_result_code),
    }


def _describe_result(result_code: str | None) -> str:
    """Translate Chess.com's result codes into a short human-readable label."""
    win_codes = {"win"}
    draw_codes = {"agreed", "repetition", "stalemate", "insufficient", "50move", "timevsinsufficient"}
    if result_code in win_codes:
        return "Won"
    if result_code in draw_codes:
        return "Drew"
    if result_code is None:
        return "Unknown"
    return "Lost"


def import_user_games(user: "User", limit: int = 25) -> dict:
    """
    Fetch and import a user's games from Chess.com into the local database.
    - Connects to Chess.com public API
    - Validates the player profile
    - Retrieves available monthly archives
    - Fetches games from the most recent archive(s)
    - Deduplicates against already imported games using game_url
    - Parses PGN, moves, openings, and player sides
    - Stores Game and Move records
    - Updates user's last_synced_at timestamp
    """
    if not user.chess_com_username or not user.chess_com_username.strip():
        raise ChessComError("No Chess.com username associated with this account.")

    username_clean = user.chess_com_username.strip()
    username_lower = username_clean.lower()

    # 1. Verify profile
    profile = fetch_player_profile(username_clean)

    # 2. Fetch archives
    archive_urls = _fetch_archive_urls(username_lower)
    if not archive_urls:
        user.last_synced_at = datetime.now(timezone.utc)
        db.session.commit()
        return {
            "imported": 0,
            "skipped": 0,
            "total_fetched": 0,
            "message": "No games found on Chess.com for this account.",
            "username": username_clean,
            "last_synced_at": user.last_synced_at.isoformat(),
        }

    # 3. Collect games from most recent archives backwards
    candidate_games: list[dict] = []
    for archive_url in reversed(archive_urls):
        try:
            archive_data = _get(archive_url)
        except Exception as exc:
            logger.warning("Failed to fetch archive %s: %s", archive_url, exc)
            continue

        monthly_games = archive_data.get("games", [])
        for game in reversed(monthly_games):
            candidate_games.append(game)
            if len(candidate_games) >= limit:
                break
        if len(candidate_games) >= limit:
            break

    imported_count = 0
    skipped_count = 0

    for game in candidate_games:
        game_url = game.get("url")
        pgn_text = game.get("pgn", "")

        # Deduplication check
        if game_url:
            existing = Game.query.filter_by(user_id=user.id, game_url=game_url).first()
            if existing:
                skipped_count += 1
                continue
        elif pgn_text:
            existing = Game.query.filter_by(user_id=user.id, pgn_raw=pgn_text).first()
            if existing:
                skipped_count += 1
                continue

        if not pgn_text or not pgn_text.strip():
            continue

        try:
            parsed = pgn_service.parse_pgn(pgn_text)
        except Exception as exc:
            logger.warning("Failed to parse PGN for game %s: %s", game_url, exc)
            continue

        headers = parsed.get("headers", {})
        white_data = game.get("white", {})
        black_data = game.get("black", {})

        white_user = white_data.get("username") or headers.get("White", "White")
        black_user = black_data.get("username") or headers.get("Black", "Black")

        is_white = white_user.lower() == username_lower
        is_black = black_user.lower() == username_lower
        owner_side = "white" if is_white else ("black" if is_black else None)

        # Result resolution
        white_res = white_data.get("result")
        black_res = black_data.get("result")
        if white_res == "win":
            result = "1-0"
        elif black_res == "win":
            result = "0-1"
        elif white_res in {"agreed", "repetition", "stalemate", "insufficient", "50move", "timevsinsufficient"}:
            result = "1/2-1/2"
        else:
            result = headers.get("Result", "*")

        # Time control
        time_control = game.get("time_control") or game.get("time_class")

        # Opening identification
        moves = parsed.get("moves", [])
        uci_moves = [m.get("move_uci") for m in moves if m.get("move_uci")]
        opening = opening_service.identify_opening_from_moves(uci_moves)

        game_date = headers.get("Date", "????.??.??")

        game_record = Game(
            user_id=user.id,
            event=headers.get("Event", "Chess.com Game"),
            site="Chess.com",
            game_date=game_date,
            round_=headers.get("Round", "-"),
            white=white_user,
            black=black_user,
            result=result,
            eco_code=opening.get("eco"),
            opening_name=opening.get("name"),
            opening_variation=opening.get("variation"),
            owner_side=owner_side,
            time_control=str(time_control) if time_control else None,
            game_url=game_url,
            initial_fen=parsed.get("initial_fen", chess.STARTING_FEN),
            pgn_raw=pgn_text,
            title=f"{white_user} vs {black_user}",
        )
        db.session.add(game_record)
        db.session.flush()

        for m in moves:
            db.session.add(Move(
                game_id=game_record.id,
                ply_number=m["ply_number"],
                move_san=m["move_san"],
                move_uci=m["move_uci"],
                fen_before=m["fen_before"],
                fen_after=m["fen_after"],
            ))

        imported_count += 1

    user.last_synced_at = datetime.now(timezone.utc)
    db.session.commit()

    # Automatically analyze the top newly imported games (up to 2) so user gets instant stats
    if imported_count > 0:
        newly_imported = (
            Game.query.filter_by(user_id=user.id)
            .order_by(Game.created_at.desc())
            .limit(2)
            .all()
        )
        for ng in newly_imported:
            ng_moves = ng.moves.order_by(Move.ply_number).all()
            if ng_moves and not any(m.classification for m in ng_moves):
                try:
                    analyzed_results = analysis_service.analyze_game_sequential(ng_moves)
                    move_by_ply = {r["ply_number"]: r for r in analyzed_results}
                    for m in ng_moves:
                        res = move_by_ply.get(m.ply_number)
                        if res:
                            m.eval_cp_before = res.get("eval_cp_before")
                            m.eval_mate_before = res.get("eval_mate_before")
                            m.eval_cp = res.get("eval_cp_after")
                            m.eval_mate = res.get("eval_mate_after")
                            m.best_move_uci = res.get("best_move_uci")
                            m.classification = res.get("classification")
                    db.session.commit()
                except Exception as exc:
                    logger.warning("Auto-analysis failed for game %d: %s", ng.id, exc)

    return {
        "imported": imported_count,
        "skipped": skipped_count,
        "total_fetched": len(candidate_games),
        "username": username_clean,
        "last_synced_at": user.last_synced_at.isoformat(),
        "avatar": profile.get("avatar"),
    }


def compute_chesscom_stats(user: "User") -> dict:
    """
    Compute Chess.com-specific metrics for the dashboard:
    - Total games imported
    - Recent games
    - White and Black games
    - Wins, losses and draws
    - Win percentage
    - Recent playing activity
    """
    games = (
        Game.query.filter_by(user_id=user.id)
        .filter((Game.site == "Chess.com") | (Game.game_url.isnot(None)))
        .order_by(Game.created_at.desc())
        .all()
    )

    total_imported = len(games)
    white_games = 0
    black_games = 0
    wins = 0
    losses = 0
    draws = 0

    recent_activity = []

    for g in games:
        side = (g.owner_side or "").lower()
        if side == "white":
            white_games += 1
            if g.result in ("1-0", "1 - 0"):
                wins += 1
                outcome = "Won"
            elif g.result in ("0-1", "0 - 1"):
                losses += 1
                outcome = "Lost"
            elif g.result in ("1/2-1/2", "0.5-0.5", "1/2 - 1/2"):
                draws += 1
                outcome = "Drew"
            else:
                outcome = "Unknown"
        elif side == "black":
            black_games += 1
            if g.result in ("0-1", "0 - 1"):
                wins += 1
                outcome = "Won"
            elif g.result in ("1-0", "1 - 0"):
                losses += 1
                outcome = "Lost"
            elif g.result in ("1/2-1/2", "0.5-0.5", "1/2 - 1/2"):
                draws += 1
                outcome = "Drew"
            else:
                outcome = "Unknown"
        else:
            if g.result in ("1/2-1/2", "0.5-0.5", "1/2 - 1/2"):
                draws += 1
                outcome = "Drew"
            else:
                outcome = "Unknown"

        if len(recent_activity) < 20:
            opponent = g.black if side == "white" else g.white
            moves = g.moves.order_by(Move.ply_number).all()
            moves_count = len(moves)
            analyzed_count = sum(1 for m in moves if m.classification)
            accuracy = None
            if analyzed_count > 0:
                try:
                    annotated = assign_move_phases([
                        {
                            "ply_number": m.ply_number,
                            "move_san": m.move_san,
                            "move_uci": m.move_uci,
                            "fen_before": m.fen_before,
                            "fen_after": m.fen_after,
                            "eval_cp_before": m.eval_cp_before,
                            "eval_mate_before": m.eval_mate_before,
                            "eval_cp": m.eval_cp,
                            "eval_mate": m.eval_mate,
                            "classification": m.classification,
                        }
                        for m in moves
                    ])
                    acc_dict = calculate_game_accuracies(annotated)
                    accuracy = acc_dict.get(side or "white", {}).get("accuracy")
                except Exception:
                    accuracy = None

            recent_activity.append({
                "game_id": g.id,
                "title": g.title or f"{g.white} vs {g.black}",
                "white": g.white,
                "black": g.black,
                "opponent": opponent,
                "side": side or "white",
                "result": g.result,
                "outcome": outcome,
                "date": g.game_date,
                "time_control": g.time_control or "Casual",
                "game_url": g.game_url,
                "is_analyzed": analyzed_count > 0,
                "accuracy": accuracy,
                "moves_count": (moves_count + 1) // 2,
            })

    total_decided = wins + losses + draws
    win_percentage = round((wins / total_decided) * 100, 1) if total_decided > 0 else 0.0

    return {
        "username": user.chess_com_username,
        "last_synced_at": user.last_synced_at.isoformat() if user.last_synced_at else None,
        "total_imported": total_imported,
        "white_games": white_games,
        "black_games": black_games,
        "wins": wins,
        "losses": losses,
        "draws": draws,
        "win_percentage": win_percentage,
        "recent_activity": recent_activity,
    }
