"""
Blunder Explanation Service
===========================

Provides in-depth, engine-backed, and AI-assisted coaching explanations
for moves classified as Inaccuracies, Mistakes, or Blunders:
- Evaluates played move vs. engine's recommended alternative
- Computes tactical and positional context
- Generates a 5-point beginner-friendly coaching explanation using Gemini
- Safely caches explanations by position and move hash to eliminate duplicate API calls
- Provides graceful deterministic fallbacks if Gemini is unavailable
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

import chess

from app.services.accuracy_service import (
    calculate_centipawn_loss,
    normalize_eval_for_ply,
)
from app.services.ai_commentary_service import (
    AIUnavailableError,
    _call_gemini,
)
from app.services.engine_service import engine_service
from app.utils.eval_utils import format_eval

logger = logging.getLogger(__name__)

# In-memory explanation cache: hash(fen_before, played_uci, best_uci) -> explanation dict
_EXPLANATION_CACHE: dict[str, dict[str, Any]] = {}


SYSTEM_PROMPT_BLUNDER = (
    "You are a supportive, insightful chess coach specializing in helping players understand their mistakes. "
    "You are provided with verified Stockfish chess engine calculations for a specific move: the position FEN, "
    "the move played, its classification (Inaccuracy, Mistake, or Blunder), the evaluation before and after, "
    "the engine's recommended best move, and the recommended continuation line (PV). "
    "You must treat all engine calculations as absolute ground truth and never invent illegal moves, unseen tactics, "
    "or unverified lines. "
    "Structure your response clearly with these 4 concise points:\n"
    "1. The Idea: Briefly mention what the player might have intended or the immediate threat.\n"
    "2. The Flaw: Explain clearly what tactical or positional drawback the played move created.\n"
    "3. The Better Way: Explain why the engine's suggested move is superior and what it accomplishes.\n"
    "4. Key Takeaway: One simple, memorable rule of thumb for future games.\n"
    "Keep language friendly, plain, and encouraging. Avoid robotic phrasing."
)


def _cache_key(fen_before: str, played_uci: str, best_move_uci: str | None) -> str:
    # Use canonical FEN without halfmove clocks for cache stability
    fen_parts = fen_before.split(" ")
    core_fen = " ".join(fen_parts[:4]) if len(fen_parts) >= 4 else fen_before
    key_str = f"{core_fen}|{played_uci}|{best_move_uci or ''}"
    return hashlib.sha256(key_str.encode("utf-8")).hexdigest()


def explain_blunder(
    fen_before: str,
    played_san: str,
    played_uci: str,
    ply_number: int,
    classification: str,
    eval_cp_before: int | None = None,
    eval_mate_before: int | None = None,
    eval_cp_after: int | None = None,
    eval_mate_after: int | None = None,
    best_move_uci: str | None = None,
    best_move_san: str | None = None,
    app_config: dict | None = None,
    depth: int = 16,
) -> dict[str, Any]:
    """
    Generate a full explanation payload for an inaccuracy, mistake, or blunder.
    Uses verified engine analysis and queries Gemini for natural-language coaching.
    """
    board_before = chess.Board(fen_before)
    is_white = board_before.turn == chess.WHITE
    player_name = "White" if is_white else "Black"
    opponent_name = "Black" if is_white else "White"

    # If best move or engine lines are missing, analyze position before the move
    lines_before = []
    try:
        lines_before = engine_service.analyze_fen(fen_before, depth=depth, multipv=2)
    except Exception as exc:
        logger.warning("Engine analysis unavailable during blunder explanation: %s", exc)
    top_line = lines_before[0] if lines_before else None

    if not best_move_uci and top_line:
        best_move_uci = top_line.best_move_uci
    if not best_move_san and top_line:
        best_move_san = top_line.best_move_san

    # Convert best move UCI to SAN if missing
    if best_move_uci and not best_move_san:
        try:
            m = chess.Move.from_uci(best_move_uci)
            if m in board_before.legal_moves:
                best_move_san = board_before.san(m)
        except Exception:
            pass

    # Normalize evals to mover perspective for centipawn loss
    cp_b, mate_b = normalize_eval_for_ply(eval_cp_before, eval_mate_before, is_white)
    cp_a, mate_a = normalize_eval_for_ply(eval_cp_after, eval_mate_after, is_white)
    cpl = calculate_centipawn_loss(cp_b, mate_b, cp_a, mate_a) or 0

    # Best move variation (PV) up to 6 plies, validated for legality
    raw_pv_san = top_line.pv_san if top_line else []
    raw_pv_uci = top_line.pv_uci if top_line else []
    engine_depth = top_line.depth if (top_line and top_line.depth) else depth

    # Validate each ply up to 6 plies on a board copy
    validated_pv_san = []
    validated_pv_uci = []
    replay_b = board_before.copy()
    for san_m, uci_m in zip(raw_pv_san[:6], raw_pv_uci[:6]):
        try:
            m = chess.Move.from_uci(uci_m)
            if m in replay_b.legal_moves:
                san_calc = replay_b.san(m)
                replay_b.push(m)
                validated_pv_san.append(san_calc)
                validated_pv_uci.append(uci_m)
            else:
                break
        except Exception:
            break

    if not validated_pv_san and best_move_san:
        validated_pv_san = [best_move_san]
    if not validated_pv_uci and best_move_uci:
        validated_pv_uci = [best_move_uci]

    best_move_eval_cp = top_line.eval_cp if top_line else eval_cp_before
    best_move_eval_mate = top_line.eval_mate if top_line else eval_mate_before

    # Check cache first
    cache_k = _cache_key(fen_before, played_uci, best_move_uci)
    if cache_k in _EXPLANATION_CACHE:
        cached_res = dict(_EXPLANATION_CACHE[cache_k])
        cached_res["cached"] = True
        return cached_res

    # Construct deterministic context
    eval_before_str = format_eval(eval_cp_before, eval_mate_before)
    eval_after_str = format_eval(eval_cp_after, eval_mate_after)
    best_eval_str = format_eval(best_move_eval_cp, best_move_eval_mate)

    user_prompt = (
        f"Position FEN: {fen_before}\n"
        f"Player to move: {player_name}\n"
        f"Move played: {played_san} ({played_uci})\n"
        f"Classification: {classification}\n"
        f"Evaluation before move: {eval_before_str} (White POV)\n"
        f"Evaluation after played move: {eval_after_str} (White POV)\n"
        f"Centipawn loss: {cpl} cp\n"
        f"Engine's recommended move: {best_move_san or best_move_uci or 'N/A'}\n"
        f"Evaluation with recommended move: {best_eval_str} (White POV)\n"
        f"Recommended line (PV): {' '.join(validated_pv_san) if validated_pv_san else 'N/A'}\n\n"
        f"Explain why {played_san} was a {classification.lower()} and why {best_move_san or 'the engine move'} is better."
    )

    ai_text = None
    ai_available = True
    ai_error = None
    try:
        ai_text = _call_gemini(SYSTEM_PROMPT_BLUNDER, user_prompt, app_config=app_config, max_tokens=450)
        if not ai_text or not isinstance(ai_text, str) or not ai_text.strip():
            raise AIUnavailableError("Empty response returned by AI model.")
    except Exception as exc:
        ai_available = False
        ai_error = str(exc)
        logger.info("AI commentary unavailable for blunder explanation: %s", exc)
        # Clean structured deterministic fallback
        ai_text = (
            f"1. The Idea: {player_name} played **{played_san}** aiming for active play, but it compromised the position.\n\n"
            f"2. The Flaw: Stockfish evaluated this as a **{classification}** (a swing of {cpl} centipawns), allowing {opponent_name} the advantage.\n\n"
            f"3. The Better Way: Playing **{best_move_san or best_move_uci}** preserves your position with an evaluation of {best_eval_str}.\n\n"
            f"4. Key Takeaway: Always calculate your opponent's direct checks, captures, and threats before finalizing your move."
        )

    response = {
        "ply_number": ply_number,
        "player": player_name,
        "played_san": played_san,
        "played_uci": played_uci,
        "classification": classification,
        "fen_before": fen_before,
        "eval_before_str": eval_before_str,
        "eval_after_str": eval_after_str,
        "centipawn_loss": cpl,
        "best_move_san": best_move_san,
        "best_move_uci": best_move_uci,
        "best_eval_str": best_eval_str,
        "pv_moves_san": validated_pv_san,
        "pv_moves_uci": validated_pv_uci,
        "engine_depth": engine_depth,
        "variation_length": len(validated_pv_san),
        "explanation": ai_text,
        "ai_available": ai_available,
        "ai_error": ai_error,
        "cached": False,
    }

    if ai_available:
        _EXPLANATION_CACHE[cache_k] = response

    return response
