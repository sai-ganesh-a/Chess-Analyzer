"""
REST API blueprint.

All endpoints return JSON using the json_success / json_error envelope
helpers. Endpoints that mutate data require an authenticated session;
read-only analysis endpoints (FEN/PGN parsing, engine analysis) are usable
anonymously so visitors can try the analysis board without registering.
"""

from __future__ import annotations

import json
import chess

from flask import current_app, jsonify, request
from flask_login import current_user, login_required

from app.api import api_bp
from app.extensions import db, limiter
from app.models import Favorite, Game, Move, Setting
from app.services import (
    ai_commentary_service,
    analysis_service,
    auto_coaching_service,
    blunder_explanation_service,
    chesscom_service,
    game_performance_service,
    opening_service,
    pgn_service,
    player_statistics_service,
)
from app.services.engine_service import engine_service
from app.utils.chess_utils import all_legal_moves, is_valid_fen
from app.utils.helpers import handle_api_errors, json_error, json_success


# ---------------------------------------------------------------------------
# Engine analysis
# ---------------------------------------------------------------------------

@api_bp.route("/analyze", methods=["POST"])
@limiter.limit("60 per minute")
@handle_api_errors
def analyze():
    """
    Analyze a FEN position with Stockfish.

    Body: { "fen": str, "depth": int (optional), "multipv": int (optional) }
    """
    payload = request.get_json(silent=True) or {}
    fen = payload.get("fen")
    if not fen or not is_valid_fen(fen):
        return json_error("A valid 'fen' field is required.", 400)

    depth = payload.get("depth")
    multipv = payload.get("multipv")

    result = analysis_service.analyze_position(fen, depth=depth, multipv=multipv)
    result["opening"] = opening_service.identify_opening_from_fen(fen) or {
        "eco": None, "name": None, "variation": None,
    }
    return json_success(result)


@api_bp.route("/analyze_move", methods=["POST"])
@limiter.limit("600 per minute")
@handle_api_errors
def analyze_move():
    """
    Analyze a single played move (before/after comparison + classification).

    Body: { "fen_before": str, "move_uci": str, "depth": int (optional) }
    """
    payload = request.get_json(silent=True) or {}
    fen_before = payload.get("fen_before")
    move_uci = payload.get("move_uci")
    depth = payload.get("depth")
    prev_opp_delta_w = payload.get("prev_opp_delta_w")
    allow_book = payload.get("allow_book", True)

    if not fen_before or not is_valid_fen(fen_before):
        return json_error("A valid 'fen_before' field is required.", 400)
    if not move_uci:
        return json_error("A 'move_uci' field is required.", 400)

    if prev_opp_delta_w is not None:
        try:
            prev_opp_delta_w = float(prev_opp_delta_w)
        except (TypeError, ValueError):
            prev_opp_delta_w = None

    result = analysis_service.analyze_move(
        fen_before,
        move_uci,
        depth=depth,
        prev_opp_delta_w=prev_opp_delta_w,
        allow_book=bool(allow_book),
    )
    return json_success(result)


@api_bp.route("/analyze_game_batch", methods=["POST"])
@limiter.limit("60 per minute")
@handle_api_errors
def analyze_game_batch():
    """
    Analyze all moves in a game batch.

    Body: { "moves": [{"fen_before": str, "move_uci": str}, ...], "depth": int (optional) }
    """
    payload = request.get_json(silent=True) or {}
    moves_payload = payload.get("moves", [])
    depth = current_app.config["ANALYSIS_DEPTH"]

    if not isinstance(moves_payload, list) or not moves_payload:
        return json_error("A non-empty 'moves' list is required.", 400)

    valid_items = [
        item for item in moves_payload
        if isinstance(item, dict)
        and item.get("fen_before")
        and is_valid_fen(item.get("fen_before"))
        and item.get("move_uci")
    ]

    results = analysis_service.analyze_game_sequential(valid_items, depth=depth)
    return json_success({"analyzed_moves": results})



@api_bp.route("/legal_moves", methods=["GET"])
@handle_api_errors
def legal_moves():
    fen = request.args.get("fen", "")
    if not fen or not is_valid_fen(fen):
        return json_error("A valid 'fen' query parameter is required.", 400)
    return json_success({"moves": all_legal_moves(fen)})


@api_bp.route("/engine_status", methods=["GET"])
def engine_status():
    return json_success({"running": engine_service.is_running})


# ---------------------------------------------------------------------------
# PGN / FEN loading
# ---------------------------------------------------------------------------

@api_bp.route("/load_pgn", methods=["POST"])
@limiter.limit("30 per minute")
@handle_api_errors
def load_pgn():
    """Body: { "pgn": str } -> parsed headers + move list + opening."""
    payload = request.get_json(silent=True) or {}
    pgn_text = payload.get("pgn", "")
    if not pgn_text.strip():
        return json_error("A non-empty 'pgn' field is required.", 400)

    try:
        parsed = pgn_service.parse_pgn(pgn_text)
    except pgn_service.PgnParseError as exc:
        return json_error(str(exc), 400)

    opening = opening_service.identify_opening_from_moves(
        [m["move_uci"] for m in parsed["moves"]]
    )
    parsed["opening"] = opening
    return json_success(parsed)


@api_bp.route("/load_fen", methods=["POST"])
@handle_api_errors
def load_fen():
    """Body: { "fen": str } -> validated/canonical FEN + position info."""
    payload = request.get_json(silent=True) or {}
    fen = payload.get("fen", "")
    try:
        canonical_fen = pgn_service.validate_fen(fen)
    except pgn_service.FenParseError as exc:
        return json_error(str(exc), 400)

    board = chess.Board(canonical_fen)
    return json_success({
        "fen": canonical_fen,
        "position_flags": analysis_service.position_flags(board),
        "material": analysis_service.material_count(board),
        "opening": opening_service.identify_opening_from_fen(canonical_fen) or {
            "eco": None, "name": None, "variation": None,
        },
    })


# ---------------------------------------------------------------------------
# Chess.com integration
# ---------------------------------------------------------------------------

@api_bp.route("/chesscom/profile/<username>", methods=["GET"])
@limiter.limit("30 per minute")
@handle_api_errors
def chesscom_profile(username: str):
    profile = chesscom_service.fetch_player_profile(username)
    return json_success(profile)


@api_bp.route("/chesscom/games/<username>", methods=["GET"])
@limiter.limit("15 per minute")
@handle_api_errors
def chesscom_games(username: str):
    """
    Fetch a Chess.com player's most recent public games (PGN included) via
    Chess.com's official public data API. No authentication is required, and
    only data the platform already exposes publicly is read.
    """
    limit = request.args.get("limit", 10, type=int)
    limit = max(1, min(limit, 25))
    games = chesscom_service.fetch_recent_games(username, limit=limit)
    return json_success({"username": username.strip().lower(), "games": games})


@api_bp.route("/chesscom/sync", methods=["POST"])
@login_required
@limiter.limit("15 per minute")
@handle_api_errors
def chesscom_sync():
    """
    Synchronize games from Chess.com for the authenticated user.
    Optionally accepts a new `username` in JSON body.
    """
    payload = request.get_json(silent=True) or {}
    new_username = payload.get("username")
    if new_username and isinstance(new_username, str):
        cleaned = new_username.strip()
        if cleaned:
            current_user.chess_com_username = cleaned
            db.session.commit()

    if not current_user.chess_com_username:
        return json_error("No Chess.com username specified for your account.", status_code=400)

    limit = payload.get("limit", 25)
    try:
        limit = max(1, min(int(limit), 50))
    except (ValueError, TypeError):
        limit = 25

    result = chesscom_service.import_user_games(current_user, limit=limit)
    return json_success(result, message="Chess.com games synchronized successfully.")


@api_bp.route("/chesscom/stats", methods=["GET"])
@login_required
@handle_api_errors
def chesscom_stats():
    """
    Return Chess.com specific overview stats for the authenticated user:
    total games, white/black breakdown, record (W/L/D), win percentage, and recent games.
    """
    stats = chesscom_service.compute_chesscom_stats(current_user)
    return json_success(stats)


@api_bp.route("/chesscom/username", methods=["PUT"])
@login_required
@handle_api_errors
def update_chesscom_username():
    """
    Update or connect Chess.com username for the authenticated user.
    """
    payload = request.get_json(silent=True) or {}
    raw_username = payload.get("username")
    if not raw_username or not isinstance(raw_username, str) or not raw_username.strip():
        current_user.chess_com_username = None
    else:
        current_user.chess_com_username = raw_username.strip()

    db.session.commit()
    return json_success({
        "chess_com_username": current_user.chess_com_username,
    }, message="Chess.com username updated.")


@api_bp.route("/chesscom/analyze_recent", methods=["POST"])
@login_required
@limiter.limit("20 per minute")
@handle_api_errors
def analyze_chesscom_recent():
    """
    Batch analyze the user's unanalyzed Chess.com games with Stockfish.
    """
    payload = request.get_json(silent=True) or {}
    limit = min(int(payload.get("limit", 5)), 10)
    depth = current_app.config["ANALYSIS_DEPTH"]

    games = (
        Game.query.filter_by(user_id=current_user.id)
        .order_by(Game.created_at.desc())
        .all()
    )
    analyzed_count = 0
    total_moves_analyzed = 0

    for game in games:
        if analyzed_count >= limit:
            break
        moves = game.moves.order_by(Move.ply_number).all()
        if not moves:
            continue
        # Skip if already fully analyzed
        if all(m.classification is not None for m in moves):
            continue

        analyzed_results = analysis_service.analyze_game_sequential(moves, depth=depth)
        move_by_ply = {r["ply_number"]: r for r in analyzed_results}
        for m in moves:
            res = move_by_ply.get(m.ply_number)
            if res:
                m.eval_cp_before = res.get("eval_cp_before")
                m.eval_mate_before = res.get("eval_mate_before")
                m.eval_cp = res.get("eval_cp_after")
                m.eval_mate = res.get("eval_mate_after")
                m.best_move_uci = res.get("best_move_uci")
                m.classification = res.get("classification")
                total_moves_analyzed += 1

        if not game.owner_side:
            u_chess = (current_user.chess_com_username or "").strip().lower()
            u_name = (current_user.username or "").strip().lower()
            w_lower = (game.white or "").strip().lower()
            b_lower = (game.black or "").strip().lower()
            if (u_chess and u_chess in w_lower) or (u_name and u_name in w_lower):
                game.owner_side = "white"
            elif (u_chess and u_chess in b_lower) or (u_name and u_name in b_lower):
                game.owner_side = "black"

        analyzed_count += 1

    db.session.commit()
    return json_success({
        "analyzed_games": analyzed_count,
        "total_moves_analyzed": total_moves_analyzed,
    }, message=f"Analyzed {analyzed_count} game(s) successfully.")


@api_bp.route("/export_pgn/<int:game_id>", methods=["GET"])
@login_required
@handle_api_errors
def export_pgn(game_id: int):
    game = Game.query.get_or_404(game_id)
    if game.user_id != current_user.id:
        return json_error("You do not have permission to access this game.", 403)

    moves = game.moves.order_by(Move.ply_number).all()
    headers = {
        "Event": game.event, "Site": game.site, "Date": game.game_date,
        "Round": game.round_, "White": game.white, "Black": game.black,
        "Result": game.result,
    }
    pgn_text = pgn_service.moves_to_pgn(
        headers, [m.move_uci for m in moves], initial_fen=game.initial_fen
    )
    return json_success({"pgn": pgn_text})


# ---------------------------------------------------------------------------
# Game persistence
# ---------------------------------------------------------------------------

@api_bp.route("/save_game", methods=["POST"])
@login_required
@limiter.limit("30 per minute")
@handle_api_errors
def save_game():
    """
    Persist a game (headers + move list) for the current user.

    Body: {
        "title": str, "headers": {...}, "initial_fen": str,
        "moves": [{"move_san","move_uci","fen_before","fen_after",
                    "eval_cp","eval_mate","best_move_uci","classification"}, ...],
        "game_id": int (optional - updates an existing game instead of creating one)
    }
    """
    payload = request.get_json(silent=True) or {}
    headers = payload.get("headers", {})
    moves_payload = payload.get("moves", [])
    initial_fen = payload.get("initial_fen", chess.STARTING_FEN)
    game_id = payload.get("game_id")

    if not is_valid_fen(initial_fen):
        return json_error("Invalid 'initial_fen'.", 400)

    if game_id:
        game = Game.query.get_or_404(game_id)
        if game.user_id != current_user.id:
            return json_error("You do not have permission to modify this game.", 403)
        Move.query.filter_by(game_id=game.id).delete(synchronize_session=False)
        db.session.flush()
        if payload.get("title") and payload["title"] != "Untitled Game":
            game.title = payload["title"]
        if headers.get("Event") and headers["Event"] != "Casual Analysis":
            game.event = headers["Event"]
        if headers.get("Site") and headers["Site"] != "Chess Analysis App":
            game.site = headers["Site"]
        if headers.get("Date") and headers["Date"] != "????.??.??":
            game.game_date = headers["Date"]
        if headers.get("Round") and headers["Round"] != "-":
            game.round_ = headers["Round"]
        if headers.get("White") and headers["White"] != "White":
            game.white = headers["White"]
        if headers.get("Black") and headers["Black"] != "Black":
            game.black = headers["Black"]
        if headers.get("Result") and headers["Result"] != "*":
            game.result = headers["Result"]
        if payload.get("notes") is not None:
            game.notes = payload["notes"]
    else:
        game = Game(user_id=current_user.id)
        db.session.add(game)
        game.title = payload.get("title", "Untitled Game")
        game.event = headers.get("Event", "Casual Analysis")
        game.site = headers.get("Site", "Chess Analysis App")
        game.game_date = headers.get("Date", "????.??.??")
        game.round_ = headers.get("Round", "-")
        game.white = headers.get("White", "White")
        game.black = headers.get("Black", "Black")
        game.result = headers.get("Result", "*")
        game.initial_fen = initial_fen
        game.notes = payload.get("notes")

    time_control = payload.get("time_control") or headers.get("TimeControl")
    if time_control:
        game.time_control = str(time_control)[:50]
    game_url = payload.get("game_url") or headers.get("Link")
    if game_url:
        game.game_url = str(game_url)[:500]

    owner_side = payload.get("owner_side")
    if owner_side in ("white", "black"):
        game.owner_side = owner_side

    uci_moves = [m.get("move_uci") for m in moves_payload if m.get("move_uci")]
    opening = opening_service.identify_opening_from_moves(uci_moves)
    game.eco_code = opening.get("eco")
    game.opening_name = opening.get("name")
    game.opening_variation = opening.get("variation")

    db.session.flush()

    for idx, m in enumerate(moves_payload, start=1):
        ply = m.get("ply_number") or idx
        san = m.get("move_san") or m.get("san") or ""
        uci = m.get("move_uci") or m.get("uci") or ""
        fb = m.get("fen_before") or ""
        fa = m.get("fen_after") or ""
        if not san or not uci:
            continue

        cp_before = m.get("eval_cp_before")
        if cp_before is not None:
            try:
                cp_before = int(round(float(cp_before)))
            except (ValueError, TypeError):
                cp_before = None

        mate_before = m.get("eval_mate_before")
        if mate_before is not None:
            try:
                mate_before = int(mate_before)
            except (ValueError, TypeError):
                mate_before = None

        cp = m.get("eval_cp")
        if cp is not None:
            try:
                cp = int(round(float(cp)))
            except (ValueError, TypeError):
                cp = None

        mate = m.get("eval_mate")
        if mate is not None:
            try:
                mate = int(mate)
            except (ValueError, TypeError):
                mate = None

        ai_comm = m.get("ai_commentary")
        if ai_comm and not isinstance(ai_comm, str):
            ai_comm = json.dumps(ai_comm)

        best_uci = m.get("best_move_uci") or m.get("best_move")
        classification = m.get("classification")

        db.session.add(Move(
            game_id=game.id,
            ply_number=int(ply),
            move_san=str(san)[:20],
            move_uci=str(uci)[:10],
            fen_before=str(fb)[:100],
            fen_after=str(fa)[:100],
            eval_cp_before=cp_before,
            eval_mate_before=mate_before,
            eval_cp=cp,
            eval_mate=mate,
            best_move_uci=str(best_uci)[:10] if best_uci else None,
            classification=str(classification)[:20] if classification else None,
            ai_commentary=ai_comm,
        ))

    db.session.commit()
    return json_success({"game_id": game.id}, message="Game saved successfully.")


def _normalize_legacy_classification(cls: str | None) -> str | None:
    if cls and cls.lower() == "missed win":
        return "Miss"
    return cls


def _safe_uci_to_san(fen_before: str | None, move_uci: str | None) -> str | None:
    if not fen_before or not move_uci:
        return None
    try:
        board = chess.Board(fen_before)
        move = chess.Move.from_uci(move_uci)
        if move in board.legal_moves:
            return board.san(move)
    except Exception:
        return None
    return None


@api_bp.route("/game/<int:game_id>", methods=["GET"])
@login_required
@handle_api_errors
def get_game(game_id: int):
    game = Game.query.get_or_404(game_id)
    if game.user_id != current_user.id:
        return json_error("You do not have permission to view this game.", 403)

    moves = game.moves.order_by(Move.ply_number).all()
    return json_success({
        "id": game.id,
        "title": game.title,
        "headers": {
            "Event": game.event, "Site": game.site, "Date": game.game_date,
            "Round": game.round_, "White": game.white, "Black": game.black,
            "Result": game.result,
        },
        "initial_fen": game.initial_fen,
        "owner_side": game.owner_side,
        "opening": {
            "eco": game.eco_code, "name": game.opening_name,
            "variation": game.opening_variation,
        },
        "notes": game.notes,
        "created_at": game.created_at.isoformat(),
        "moves": [
            {
                "ply_number": m.ply_number, "move_san": m.move_san, "move_uci": m.move_uci,
                "fen_before": m.fen_before, "fen_after": m.fen_after,
                "eval_cp_before": m.eval_cp_before, "eval_mate_before": m.eval_mate_before,
                "eval_cp": m.eval_cp, "eval_mate": m.eval_mate,
                "best_move_uci": m.best_move_uci,
                "best_move_san": _safe_uci_to_san(m.fen_before, m.best_move_uci),
                "classification": _normalize_legacy_classification(m.classification),
                "ai_commentary": m.ai_commentary,
            }
            for m in moves
        ],
    })


@api_bp.route("/game/<int:game_id>/performance_report", methods=["GET"])
@login_required
@handle_api_errors
def game_performance_report(game_id: int):
    """
    Generate the complete Game Performance Report for an analyzed game.
    """
    game = Game.query.get(game_id)
    if not game:
        return json_error("Game not found.", 404)
    if game.user_id != current_user.id:
        return json_error("You do not have permission to view this report.", 403)

    moves = game.moves.order_by(Move.ply_number).all()
    move_dicts = [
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
            "best_move_uci": m.best_move_uci,
            "classification": m.classification,
        }
        for m in moves
    ]
    game_dict = {
        "id": game.id,
        "title": game.title,
        "event": game.event,
        "site": game.site,
        "game_date": game.game_date,
        "round": game.round_,
        "white": game.white,
        "black": game.black,
        "result": game.result,
        "eco_code": game.eco_code,
        "opening_name": game.opening_name,
        "opening_variation": game.opening_variation,
        "owner_side": game.owner_side,
    }
    report = game_performance_service.generate_game_performance_report(
        game_dict, move_dicts, perspective_side=game.owner_side
    )
    return json_success(report)


@api_bp.route("/game/<int:game_id>/run_review", methods=["POST"])
@login_required
@handle_api_errors
def run_game_review(game_id: int):
    """
    Run Stockfish Game Review on an entire saved game.
    Evaluates every move, calculates classifications (Brilliant, Best, Blunder, etc.),
    saves eval_cp, eval_mate, best_move_uci, and classification directly to the database,
    and returns the updated performance report.
    """
    game = Game.query.get_or_404(game_id)
    if game.user_id != current_user.id:
        return json_error("You do not have permission to analyze this game.", 403)

    moves = game.moves.order_by(Move.ply_number).all()
    if not moves:
        return json_error("Game has no moves to analyze.", 400)

    depth = current_app.config["ANALYSIS_DEPTH"]

    # Resolve owner_side if not set
    if not game.owner_side:
        u_chess = (current_user.chess_com_username or "").strip().lower()
        u_name = (current_user.username or "").strip().lower()
        w_lower = (game.white or "").strip().lower()
        b_lower = (game.black or "").strip().lower()
        if (u_chess and u_chess in w_lower) or (u_name and u_name in w_lower):
            game.owner_side = "white"
        elif (u_chess and u_chess in b_lower) or (u_name and u_name in b_lower):
            game.owner_side = "black"

    analyzed_results = analysis_service.analyze_game_sequential(moves, depth=depth)
    move_by_ply = {r["ply_number"]: r for r in analyzed_results}
    for m in moves:
        res = move_by_ply.get(m.ply_number)
        if res:
            m.eval_cp_before = res.get("eval_cp_before")
            m.eval_mate_before = res.get("eval_mate_before")
            m.eval_cp = res.get("eval_cp_after")
            m.eval_mate = res.get("eval_mate_after")
            m.best_move_uci = res.get("best_move_uci")
            m.classification = res.get("classification")

    db.session.commit()

    move_dicts = [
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
            "best_move_uci": m.best_move_uci,
            "classification": m.classification,
        }
        for m in moves
    ]
    game_dict = {
        "id": game.id,
        "title": game.title,
        "event": game.event,
        "site": game.site,
        "game_date": game.game_date,
        "round": game.round_,
        "white": game.white,
        "black": game.black,
        "result": game.result,
        "eco_code": game.eco_code,
        "opening_name": game.opening_name,
        "opening_variation": game.opening_variation,
        "owner_side": game.owner_side,
    }
    report = game_performance_service.generate_game_performance_report(
        game_dict, move_dicts, perspective_side=game.owner_side
    )
    return json_success(report, message="Game review completed successfully.")


@api_bp.route("/analyze_game_report", methods=["POST"])
@handle_api_errors
def analyze_game_report():
    """
    Generate a live Game Performance Report from client-submitted analyzed moves
    (usable both before and after saving the game).
    """
    payload = request.get_json(silent=True) or {}
    game_info = payload.get("game_info", {})
    moves = payload.get("moves", [])
    perspective_side = payload.get("perspective_side", "white")

    report = game_performance_service.generate_game_performance_report(
        game_info, moves, perspective_side=perspective_side
    )
    return json_success(report)



@api_bp.route("/game/<int:game_id>", methods=["DELETE"])
@login_required
@handle_api_errors
def delete_game(game_id: int):
    game = Game.query.get_or_404(game_id)
    if game.user_id != current_user.id:
        return json_error("You do not have permission to delete this game.", 403)
    db.session.delete(game)
    db.session.commit()
    return json_success(message="Game deleted.")


@api_bp.route("/history", methods=["GET"])
@login_required
@handle_api_errors
def history():
    page = request.args.get("page", 1, type=int)
    per_page = min(request.args.get("per_page", 20, type=int), 100)

    pagination = (
        Game.query.filter_by(user_id=current_user.id)
        .order_by(Game.updated_at.desc())
        .paginate(page=page, per_page=per_page, error_out=False)
    )

    return json_success({
        "games": [
            {
                "id": g.id, "title": g.title, "white": g.white, "black": g.black,
                "result": g.result, "opening_name": g.opening_name, "eco_code": g.eco_code,
                "updated_at": g.updated_at.isoformat(), "move_count": g.moves.count(),
            }
            for g in pagination.items
        ],
        "page": pagination.page,
        "pages": pagination.pages,
        "total": pagination.total,
    })


# ---------------------------------------------------------------------------
# Favorites
# ---------------------------------------------------------------------------

@api_bp.route("/favorites", methods=["POST"])
@login_required
@handle_api_errors
def add_favorite():
    payload = request.get_json(silent=True) or {}
    fen = payload.get("fen")
    if fen and not is_valid_fen(fen):
        return json_error("Invalid 'fen'.", 400)

    favorite = Favorite(
        user_id=current_user.id,
        game_id=payload.get("game_id"),
        fen=fen,
        label=payload.get("label", "Untitled Position"),
        notes=payload.get("notes"),
    )
    db.session.add(favorite)
    db.session.commit()
    return json_success({"favorite_id": favorite.id}, message="Added to favorites.")


@api_bp.route("/favorites/<int:favorite_id>", methods=["DELETE"])
@login_required
@handle_api_errors
def remove_favorite(favorite_id: int):
    favorite = Favorite.query.get_or_404(favorite_id)
    if favorite.user_id != current_user.id:
        return json_error("You do not have permission to remove this favorite.", 403)
    db.session.delete(favorite)
    db.session.commit()
    return json_success(message="Removed from favorites.")


# ---------------------------------------------------------------------------
# Profile / settings
# ---------------------------------------------------------------------------

@api_bp.route("/profile", methods=["GET"])
@login_required
@handle_api_errors
def profile():
    settings = current_user.settings or Setting(user_id=current_user.id)
    return json_success({
        "username": current_user.username,
        "email": current_user.email,
        "chess_com_username": current_user.chess_com_username,
        "created_at": current_user.created_at.isoformat(),
        "last_login_at": current_user.last_login_at.isoformat() if current_user.last_login_at else None,
        "last_synced_at": current_user.last_synced_at.isoformat() if current_user.last_synced_at else None,
        "total_games": current_user.games.count(),
        "total_favorites": current_user.favorites.count(),
        "settings": {
            "theme": settings.theme,
            "board_theme": settings.board_theme,
            "piece_theme": settings.piece_theme,
            "show_coordinates": settings.show_coordinates,
            "show_legal_moves": settings.show_legal_moves,
            "auto_analyze": settings.auto_analyze,
            "engine_depth": settings.engine_depth,
            "engine_multipv": settings.engine_multipv,
        },
    })


@api_bp.route("/profile", methods=["PUT"])
@login_required
@handle_api_errors
def update_profile():
    payload = request.get_json(silent=True) or {}
    settings = current_user.settings
    if settings is None:
        settings = Setting(user_id=current_user.id)
        db.session.add(settings)

    for field in (
        "theme", "board_theme", "piece_theme", "show_coordinates",
        "show_legal_moves", "auto_analyze", "engine_depth", "engine_multipv",
    ):
        if field in payload:
            setattr(settings, field, payload[field])

    if "chess_com_username" in payload:
        raw_handle = payload["chess_com_username"]
        current_user.chess_com_username = raw_handle.strip() if (raw_handle and isinstance(raw_handle, str)) else None

    db.session.commit()
    return json_success(message="Settings updated.")


# ---------------------------------------------------------------------------
@api_bp.route("/ai/comment_move", methods=["POST"])
@login_required
@limiter.limit("60 per hour")
@handle_api_errors
def ai_comment_move():
    """
    Generate an AI coaching comment for a single move.

    Body: {
        "move_san": str, "ply_number": int, "classification": str,
        "eval_cp_before": int, "eval_cp_after": int, "best_move_san": str,
        "game_id": int (optional)
    }
    """
    payload = request.get_json(silent=True) or {}
    if not payload.get("move_san"):
        return json_error("A 'move_san' field is required.", 400)

    result = auto_coaching_service.generate_ai_explanation_single(payload, app_config=current_app.config)

    # If game_id provided, save to DB
    game_id = payload.get("game_id")
    ply_number = payload.get("ply_number")
    if game_id and ply_number:
        game = Game.query.filter_by(id=game_id, user_id=current_user.id).first()
        if game:
            move = game.moves.filter_by(ply_number=ply_number).first()
            if move:
                move.ai_commentary = json.dumps(result)
                db.session.commit()

    return json_success(result)


@api_bp.route("/ai/auto_coach_game", methods=["POST"])
@login_required
@limiter.limit("120 per minute")
@handle_api_errors
def auto_coach_game():
    """
    Automatically generate or retrieve AI move explanations for game moves.
    Body: { "moves": [ ... ], "game_id": int (optional) }
    """
    payload = request.get_json(silent=True) or {}
    moves = payload.get("moves", [])
    game_id = payload.get("game_id")

    if not isinstance(moves, list) or not moves:
        return json_error("A non-empty 'moves' list is required.", 400)

    explanations = auto_coaching_service.batch_comment_moves(
        moves_data=moves,
        game_id=game_id,
        user_id=current_user.id if current_user.is_authenticated else None,
        app_config=current_app.config,
    )
    return json_success({"explanations": explanations})


@api_bp.route("/ai/suggest_move", methods=["POST"])
@login_required
@limiter.limit("60 per hour")
@handle_api_errors
def ai_suggest_move():
    """
    Generate a one-sentence AI narration of Stockfish's top move for the
    current (not-yet-played) position -- to caption the live board.

    Body: {
        "fen": str, "best_move_san": str, "turn": "white" | "black",
        "eval_cp": int (optional), "eval_mate": int (optional)
    }
    """
    payload = request.get_json(silent=True) or {}
    fen = payload.get("fen")
    best_move_san = payload.get("best_move_san")
    turn = payload.get("turn", "white")

    if not fen or not is_valid_fen(fen):
        return json_error("A valid 'fen' field is required.", 400)
    if not best_move_san:
        return json_error("A 'best_move_san' field is required.", 400)

    result = ai_commentary_service.suggest_move(
        fen=fen,
        best_move_san=best_move_san,
        turn=turn,
        eval_cp=payload.get("eval_cp"),
        eval_mate=payload.get("eval_mate"),
        app_config=current_app.config,
    )
    return json_success(result)


@api_bp.route("/ai/summarize_game", methods=["POST"])
@login_required
@limiter.limit("10 per hour")
@handle_api_errors
def ai_summarize_game():
    """
    Generate a natural-language recap of a single reviewed game.

    Body: {
        "moves": [{"ply_number", "move_san", "classification", "eval_cp",
                    "eval_mate", "best_move_san"}, ...],   # from a completed Game Review
        "player_side": "white" | "black",
        "opening": {"name", "eco", "variation"} (optional),
        "headers": {...} (optional)
    }
    """
    payload = request.get_json(silent=True) or {}
    moves = payload.get("moves", [])
    player_side = payload.get("player_side", "white")

    if player_side not in ("white", "black"):
        return json_error("player_side must be 'white' or 'black'.", 400)
    if not moves:
        return json_error("No moves supplied. Run a Game Review before requesting a summary.", 400)

    result = ai_commentary_service.summarize_single_game(
        moves=moves,
        player_side=player_side,
        opening=payload.get("opening"),
        headers=payload.get("headers"),
        app_config=current_app.config,
    )
    return json_success(result)


@api_bp.route("/ai/pattern_summary", methods=["GET"])
@login_required
@limiter.limit("10 per hour")
@handle_api_errors
def ai_pattern_summary():
    """
    Generate a coaching summary of recurring patterns across the current
    user's saved, reviewed games (i.e. games with an `owner_side` recorded
    and at least some classified moves).
    """
    limit = request.args.get("limit", 15, type=int)
    limit = max(1, min(limit, 50))

    candidate_games = (
        Game.query.filter(Game.user_id == current_user.id, Game.owner_side.isnot(None))
        .order_by(Game.updated_at.desc())
        .limit(limit)
        .all()
    )

    games_payload = []
    for game in candidate_games:
        moves = game.moves.order_by(Move.ply_number).all()
        games_payload.append({
            "player_side": game.owner_side,
            "moves": [
                {
                    "ply_number": m.ply_number, "move_san": m.move_san,
                    "classification": _normalize_legacy_classification(m.classification),
                    "eval_cp": m.eval_cp, "eval_mate": m.eval_mate,
                }
                for m in moves
            ],
        })

    result = ai_commentary_service.summarize_patterns(games_payload, app_config=current_app.config)
    return json_success(result)


# ---------------------------------------------------------------------------
# Dashboard Analytics & Blunder Explanation
# ---------------------------------------------------------------------------

@api_bp.route("/dashboard/stats", methods=["GET"])
@login_required
@handle_api_errors
def dashboard_stats():
    """
    Retrieve aggregated accuracy, trend, and phase metrics for the Player Accuracy Dashboard.
    Query parameters:
    - range: '7d' | '30d' | '90d' | 'all' (default: 'all')
    - color: 'all' | 'white' | 'black' (default: 'all')
    - result: 'all' | 'win' | 'loss' | 'draw' (default: 'all')
    - opening: substring / ECO filter (optional)
    """
    date_range = request.args.get("range", "all")
    color = request.args.get("color", "all")
    game_result = request.args.get("result", "all")
    opening = request.args.get("opening")

    data = player_statistics_service.compute_player_dashboard_data(
        user_id=current_user.id,
        date_range=date_range,
        color=color,
        result=game_result,
        opening=opening,
    )
    return json_success(data)


@api_bp.route("/blunder_explanation", methods=["POST"])
@limiter.limit("60 per hour")
@handle_api_errors
def blunder_explanation():
    """
    Generate an in-depth engine comparison and AI coaching explanation for
    a move classified as an Inaccuracy, Mistake, or Blunder.

    Body: {
        "fen_before": str,
        "played_san": str,
        "played_uci": str,
        "ply_number": int,
        "classification": str,
        "eval_cp_before": int (optional),
        "eval_mate_before": int (optional),
        "eval_cp_after": int (optional),
        "eval_mate_after": int (optional),
        "best_move_uci": str (optional),
        "best_move_san": str (optional)
    }
    """
    payload = request.get_json(silent=True) or {}
    fen_before = payload.get("fen_before")
    played_san = payload.get("played_san")
    played_uci = payload.get("played_uci")
    ply_number = payload.get("ply_number", 1)
    classification = payload.get("classification", "Mistake")

    if not fen_before or not is_valid_fen(fen_before):
        return json_error("A valid 'fen_before' field is required.", 400)
    if not played_san or not played_uci:
        return json_error("Both 'played_san' and 'played_uci' are required.", 400)

    result = blunder_explanation_service.explain_blunder(
        fen_before=fen_before,
        played_san=played_san,
        played_uci=played_uci,
        ply_number=ply_number,
        classification=classification,
        eval_cp_before=payload.get("eval_cp_before"),
        eval_mate_before=payload.get("eval_mate_before"),
        eval_cp_after=payload.get("eval_cp_after"),
        eval_mate_after=payload.get("eval_mate_after"),
        best_move_uci=payload.get("best_move_uci"),
        best_move_san=payload.get("best_move_san"),
        app_config=current_app.config,
    )
    return json_success(result)

