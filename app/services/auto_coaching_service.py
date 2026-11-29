"""
Auto Coaching Service
=====================

Provides automatic, persistent AI move coaching explanations for analyzed chess games.
Supports both Google Gemini LLM generation and deterministic, chess-rule-grounded fallbacks
to guarantee 100% reliability, zero-crashing, and compliance with bounded concurrency.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from app.extensions import db
from app.models import Game, Move
from app.services.ai_commentary_service import _call_gemini, AIUnavailableError
from app.utils.chess_utils import is_white_move_from_move

logger = logging.getLogger(__name__)


def _sanitize_text(text: str) -> str:
    """Clean up whitespace and quotes."""
    return re.sub(r"\s+", " ", text).strip()


def generate_rule_based_explanation(move_dict: dict[str, Any]) -> dict[str, Any]:
    """
    Generate an insightful, deterministic chess coaching explanation based on
    Stockfish evaluation swing, move classification, piece movement, and tactical flags.
    Never fails or makes network requests.
    """
    ply_number = move_dict.get("ply_number", 1)
    move_num = (ply_number + 1) // 2
    is_white = is_white_move_from_move(move_dict)
    player = "White" if is_white else "Black"
    move_san = move_dict.get("move_san", "Move")
    classification = move_dict.get("classification") or "Played Move"
    best_move_san = move_dict.get("best_move_san")

    eval_before_cp = move_dict.get("eval_cp_before")
    eval_after_cp = move_dict.get("eval_cp_after")
    eval_before_mate = move_dict.get("eval_mate_before")
    eval_after_mate = move_dict.get("eval_mate_after")

    # Mover's perspective evaluation
    norm_before = eval_before_cp if is_white else (-eval_before_cp if eval_before_cp is not None else None)
    norm_after = eval_after_cp if is_white else (-eval_after_cp if eval_after_cp is not None else None)

    loss_cp = 0
    if norm_before is not None and norm_after is not None:
        loss_cp = max(0, norm_before - norm_after)

    # Move attributes
    is_check = "+" in move_san
    is_mate = "#" in move_san
    is_capture = "x" in move_san
    is_kingside_castle = move_san in ("O-O", "0-0")
    is_queenside_castle = move_san in ("O-O-O", "0-0-0")

    # Overview
    overview = f"Move {move_num} {player} played {move_san} ({classification})."

    # What Happened
    if is_mate:
        what_happened = f"Delivers an immediate checkmate with {move_san}, concluding the game victoriously."
    elif is_kingside_castle or is_queenside_castle:
        what_happened = "Safeguards the king and activates the rook toward central files for rapid transition into the middlegame."
    elif is_capture:
        what_happened = f"Tactically captures on {move_san[-2:]}, directly altering the material count and tactical tension on the board."
    elif is_check:
        what_happened = f"Applies immediate pressure on the opponent's king with check, forcing an immediate defensive response."
    elif classification == "Book Move":
        what_happened = f"Executes established theoretical opening principles, developing pieces and staking claims in the center."
    elif classification in ("Brilliant", "Great Move"):
        what_happened = f"Finds a sharp, high-impact tactical resource with {move_san} that dramatically strengthens {player}'s position."
    elif classification == "Best":
        what_happened = f"Optimum move identified by the engine, maximizing piece harmony and maintaining active control."
    elif classification == "Excellent":
        what_happened = f"A very strong continuation that maintains the initiative and keeps position dynamics firmly under control."
    elif classification == "Good":
        what_happened = f"A solid, sensible move that keeps the position balanced without conceding major tactical concessions."
    elif classification == "Inaccuracy":
        what_happened = f"Slight positional concession that allows the opponent a small window to equalize or seize minor initiative."
    elif classification == "Mistake":
        what_happened = f"Noticeable error that surrenders significant advantage ({loss_cp} centipawns), shifting positional control."
    elif classification in ("Blunder", "Missed win"):
        what_happened = f"Severe tactical oversight that drastically swings winning probability in favor of the opponent."
    else:
        what_happened = f"Played move that alters the board state and invites positional evaluation."

    # Engine Perspective
    eval_str_before = f"{eval_before_cp / 100:+.2f}" if eval_before_cp is not None else "even"
    eval_str_after = f"{eval_after_cp / 100:+.2f}" if eval_after_cp is not None else "even"

    if eval_after_mate is not None:
        engine_perspective = f"Forced mate in {abs(eval_after_mate)} detected."
    elif classification in ("Best", "Book Move", "Forced Move"):
        engine_perspective = f"Stockfish rates the position at {eval_str_after}. This move aligns with top engine recommendations."
    elif best_move_san and best_move_san != move_san:
        engine_perspective = (
            f"Evaluation shifted from {eval_str_before} to {eval_str_after} ({loss_cp} cp loss). "
            f"Stockfish preferred {best_move_san} for greater tactical and structural security."
        )
    else:
        engine_perspective = f"Evaluation sits at {eval_str_after}. Engine classifies this as {classification}."

    # Coaching Lesson
    if classification in ("Blunder", "Mistake", "Missed win"):
        coaching_lesson = (
            "Double-check all opponent checks, captures, and threats before committing your move. "
            "Prioritize piece security over immediate attacking urges."
        )
    elif classification == "Inaccuracy":
        coaching_lesson = "Look for moves that fulfill multiple purposes simultaneously: improve a piece and restrict opponent counterplay."
    elif is_kingside_castle or is_queenside_castle:
        coaching_lesson = "King safety early in the game creates a solid foundation for middlegame attacks."
    elif classification == "Book Move":
        coaching_lesson = "Opening theory aims for rapid development, king safety, and early central space control."
    else:
        coaching_lesson = "Consistent active piece placement and coordination create long-term positional advantages."

    return {
        "ply_number": ply_number,
        "move_san": move_san,
        "player": player,
        "classification": classification,
        "overview": overview,
        "what_happened": what_happened,
        "comment": what_happened,
        "explanation": what_happened,
        "engine_perspective": engine_perspective,
        "coaching_lesson": coaching_lesson,
        "source": "engine",
    }


def generate_ai_explanation_single(
    move_dict: dict[str, Any],
    app_config: dict | None = None,
) -> dict[str, Any]:
    """
    Attempt to generate a high quality narrative coaching explanation via Gemini.
    Falls back gracefully to rule-based explanation on any error or missing key.
    """
    rule_fallback = generate_rule_based_explanation(move_dict)

    ply_number = move_dict.get("ply_number", 1)
    move_num = (ply_number + 1) // 2
    is_white = is_white_move_from_move(move_dict)
    player = "White" if is_white else "Black"
    move_san = move_dict.get("move_san", "Move")
    classification = move_dict.get("classification") or "Played Move"
    best_move_san = move_dict.get("best_move_san")

    eval_before = move_dict.get("eval_cp_before")
    eval_after = move_dict.get("eval_cp_after")
    eval_str_b = f"{eval_before / 100:+.2f}" if eval_before is not None else "N/A"
    eval_str_a = f"{eval_after / 100:+.2f}" if eval_after is not None else "N/A"

    system_prompt = (
        "You are an expert, analytical grandmaster chess coach. "
        "Analyze the single move provided and produce a structured coaching critique that directly references the classification, the evaluation change (eval_cp_after), and Stockfish's best alternative move.\n"
        "Return ONLY a valid JSON object with the following three string keys:\n"
        "{\n"
        '  "what_happened": "A concise paragraph explaining specifically why the played move succeeded or failed in this exact position, referencing concrete tactical or structural consequences.",\n'
        '  "engine_perspective": "A concise sentence explaining the Stockfish evaluation change and specifically why the Stockfish suggested alternative move (best_move_san) was better.",\n'
        '  "coaching_lesson": "A concise sentence stating a practical, actionable chess principle derived directly from this move."\n'
        "}\n"
        "Do NOT use generic platitudes like 'Chess is hard' or 'Keep practicing'. Be precise and position-specific. Do NOT dispute Stockfish's evaluation. Output pure JSON without markdown backticks."
    )

    user_prompt = (
        f"Move Number: {move_num} ({player})\n"
        f"Move Played: {move_san}\n"
        f"Classification: {classification}\n"
        f"Stockfish Eval Before: {eval_str_b}\n"
        f"Stockfish Eval After: {eval_str_a}\n"
        f"Stockfish Alternative: {best_move_san or 'None'}\n"
    )

    try:
        raw_text = _call_gemini(system_prompt, user_prompt, app_config=app_config, max_tokens=250)
        # Strip code fences if present
        clean_text = re.sub(r"^```(?:json)?\s*", "", raw_text.strip(), flags=re.IGNORECASE)
        clean_text = re.sub(r"\s*```$", "", clean_text).strip()
        try:
            data = json.loads(clean_text)
            if not isinstance(data, dict):
                data = {"what_happened": clean_text}
        except Exception:
            data = {"what_happened": clean_text}

        what_happened = _sanitize_text(data.get("what_happened") or data.get("comment") or clean_text)
        return {
            "ply_number": ply_number,
            "move_san": move_san,
            "player": player,
            "classification": classification,
            "overview": rule_fallback["overview"],
            "what_happened": what_happened,
            "comment": what_happened,
            "explanation": what_happened,
            "engine_perspective": _sanitize_text(data.get("engine_perspective", rule_fallback["engine_perspective"])),
            "coaching_lesson": _sanitize_text(data.get("coaching_lesson", rule_fallback["coaching_lesson"])),
            "source": "gemini",
        }
    except Exception as exc:
        logger.info("AI move explanation falling back to rule engine for ply %s: %s", ply_number, exc)

    return rule_fallback


def batch_comment_moves(
    moves_data: list[dict[str, Any]],
    game_id: int | None = None,
    user_id: int | None = None,
    app_config: dict | None = None,
) -> dict[int, dict[str, Any]]:
    """
    Generate coaching explanations for a list of moves, respecting database caching.
    Returns mapping of ply_number -> explanation dictionary.
    """
    results: dict[int, dict[str, Any]] = {}
    db_game = None

    if game_id and user_id:
        db_game = Game.query.filter_by(id=game_id, user_id=user_id).first()

    db_moves_map: dict[int, Move] = {}
    if db_game:
        for m in db_game.moves:
            db_moves_map[m.ply_number] = m

    for move_dict in moves_data:
        ply = move_dict.get("ply_number", 1)

        # 1. Check if explanation is already cached in database
        db_move = db_moves_map.get(ply)
        if db_move and db_move.ai_commentary:
            try:
                cached = json.loads(db_move.ai_commentary)
                if isinstance(cached, dict) and cached.get("what_happened"):
                    results[ply] = cached
                    continue
            except Exception:
                pass

        # 2. Check if explanation already attached to client move_dict
        if move_dict.get("ai_commentary"):
            try:
                cached = json.loads(move_dict["ai_commentary"]) if isinstance(move_dict["ai_commentary"], str) else move_dict["ai_commentary"]
                if isinstance(cached, dict) and cached.get("what_happened"):
                    results[ply] = cached
                    continue
            except Exception:
                pass

        # 3. Generate new explanation
        explanation = generate_ai_explanation_single(move_dict, app_config=app_config)
        results[ply] = explanation

        # 4. Save to database if game exists
        if db_move:
            db_move.ai_commentary = json.dumps(explanation)

    if db_game:
        try:
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            logger.error("Failed to commit AI commentaries to database: %s", exc)

    return results
