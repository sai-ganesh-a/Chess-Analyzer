"""
AI Commentary Service (Google Gemini)
======================================

Generates natural-language coaching summaries from move-classification data
that Stockfish has already produced. This service never asks the LLM to
evaluate a chess position or judge a move on its own -- all chess judgments
(evaluations, classifications, best moves) come from the deterministic
Stockfish-backed analysis pipeline (see analysis_service.py). The LLM's only
job here is to turn already-computed statistics into readable, encouraging
coaching language.

Uses Google's Gemini API (via the `google-genai` SDK), which offers a free
tier through Google AI Studio (https://aistudio.google.com/apikey) -- no
billing setup required to get started.

Two summary types are supported:

- `summarize_single_game(...)`   -- a narrative recap of one reviewed game.
- `summarize_patterns(...)`      -- recurring-weakness insight aggregated
                                     across a player's saved games.

Requires a GEMINI_API_KEY environment variable. If it is not configured,
callers receive a clear AIUnavailableError rather than a confusing failure.
"""

from __future__ import annotations

import logging
from collections import Counter

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-2.0-flash"

# Ply thresholds used to bucket a move into a rough game phase. These are
# heuristic (as is any such split) and intentionally simple.
OPENING_PLY_LIMIT = 20
MIDDLEGAME_PLY_LIMIT = 40

NEGATIVE_CLASSIFICATIONS = {"Mistake", "Blunder", "Miss", "Missed win", "Inaccuracy"}
POSITIVE_CLASSIFICATIONS = {"Best", "Excellent", "Great Move", "Brilliant"}


class AIUnavailableError(RuntimeError):
    """Raised when the AI coaching feature cannot run (missing key, API error, etc.)."""


_client = None
_configured_model = DEFAULT_MODEL


def init_app(app) -> None:
    """Bind configuration (API key presence, model name) from the Flask app."""
    global _configured_model
    _configured_model = app.config.get("AI_MODEL", DEFAULT_MODEL)


def _get_client(app_config: dict | None = None):
    """Lazily construct the Gemini client. Raises if no API key is configured."""
    global _client
    if _client is not None:
        return _client

    import os
    api_key = (app_config or {}).get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise AIUnavailableError(
            "AI coaching is not configured. Set the GEMINI_API_KEY environment variable "
            "to enable this feature. Get a free key at https://aistudio.google.com/apikey"
        )

    try:
        from google import genai
    except ImportError as exc:
        raise AIUnavailableError(
            "The 'google-genai' package is not installed. Run `pip install google-genai` "
            "to enable AI coaching."
        ) from exc

    _client = genai.Client(api_key=api_key)
    return _client


def _call_gemini(system_prompt: str, user_prompt: str, app_config: dict | None = None, max_tokens: int = 700) -> str:
    client = _get_client(app_config)
    try:
        from google.genai import types

        response = client.models.generate_content(
            model=_configured_model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                max_output_tokens=max_tokens,
                temperature=0.4,
            ),
        )
        text = (response.text or "").strip()
    except Exception as exc:  # noqa: BLE001 - surface any SDK/network/parsing error uniformly
        logger.error("Gemini API call failed: %s", exc)
        raise AIUnavailableError(
            "Could not reach the AI coaching service right now. Please try again shortly."
        ) from exc

    if not text:
        raise AIUnavailableError(
            "The AI coaching service returned an empty response. Please try again."
        )
    return text


# ---------------------------------------------------------------------------
# Stats aggregation (deterministic; no LLM involved)
# ---------------------------------------------------------------------------

def _phase_for_ply(ply_number: int) -> str:
    if ply_number <= OPENING_PLY_LIMIT:
        return "opening"
    if ply_number <= MIDDLEGAME_PLY_LIMIT:
        return "middlegame"
    return "endgame"


def _moves_for_side(moves: list[dict], player_side: str) -> list[dict]:
    """Filter a move list down to only the plies played by `player_side` ('white'/'black')."""
    is_white_ply = lambda ply: ply % 2 == 1  # noqa: E731
    if player_side == "white":
        return [m for m in moves if is_white_ply(m["ply_number"])]
    return [m for m in moves if not is_white_ply(m["ply_number"])]


def compute_single_game_stats(moves: list[dict], player_side: str) -> dict:
    """
    Build a compact, structured stats summary for one game, from the
    player's own perspective. `moves` must already carry `classification`,
    `eval_cp` / `eval_mate`, `ply_number`, `move_san`, and optionally
    `best_move_san` (i.e. the output of a completed Game Review pass).
    """
    own_moves = _moves_for_side(moves, player_side)
    classification_counts = Counter(m.get("classification") for m in own_moves if m.get("classification"))

    phase_counts: dict[str, Counter] = {"opening": Counter(), "middlegame": Counter(), "endgame": Counter()}
    for m in own_moves:
        classification = m.get("classification")
        if not classification:
            continue
        phase = _phase_for_ply(m["ply_number"])
        phase_counts[phase][classification] += 1

    worst_moments = sorted(
        (m for m in own_moves if m.get("classification") in NEGATIVE_CLASSIFICATIONS),
        key=lambda m: _severity_rank(m.get("classification")),
    )[:5]

    return {
        "total_moves_played": len(own_moves),
        "classification_counts": dict(classification_counts),
        "phase_breakdown": {phase: dict(counts) for phase, counts in phase_counts.items()},
        "worst_moments": [
            {
                "ply_number": m["ply_number"],
                "move_san": m["move_san"],
                "classification": m["classification"],
                "best_move_san": m.get("best_move_san"),
            }
            for m in worst_moments
        ],
    }


def _severity_rank(classification: str | None) -> int:
    order = {"Blunder": 0, "Mistake": 1, "Miss": 2, "Missed win": 2, "Inaccuracy": 3}
    return order.get(classification, 99)


def compute_pattern_stats(games: list[dict]) -> dict:
    """
    Aggregate classification/phase statistics across multiple games (each
    game dict must have `moves` [with classification/ply_number/eval fields]
    and `player_side`). Used for the cross-game "pattern summary" feature.
    """
    total_classification_counts: Counter = Counter()
    total_phase_counts = {"opening": Counter(), "middlegame": Counter(), "endgame": Counter()}
    games_analyzed = 0
    total_moves = 0

    for game in games:
        moves = game.get("moves", [])
        player_side = game.get("player_side", "white")
        own_moves = _moves_for_side(moves, player_side)
        if not any(m.get("classification") for m in own_moves):
            continue  # skip games that were never run through Game Review

        games_analyzed += 1
        for m in own_moves:
            classification = m.get("classification")
            if not classification:
                continue
            total_classification_counts[classification] += 1
            total_moves += 1
            phase = _phase_for_ply(m["ply_number"])
            total_phase_counts[phase][classification] += 1

    negative_by_phase = {
        phase: sum(count for label, count in counts.items() if label in NEGATIVE_CLASSIFICATIONS)
        for phase, counts in total_phase_counts.items()
    }
    worst_phase = max(negative_by_phase, key=negative_by_phase.get) if any(negative_by_phase.values()) else None

    return {
        "games_analyzed": games_analyzed,
        "total_moves_analyzed": total_moves,
        "classification_counts": dict(total_classification_counts),
        "phase_breakdown": {phase: dict(counts) for phase, counts in total_phase_counts.items()},
        "worst_phase": worst_phase,
    }


# ---------------------------------------------------------------------------
# LLM-generated narratives (built on top of the stats above)
# ---------------------------------------------------------------------------

SYSTEM_PROMPT_GAME = (
    "You are a supportive, concise chess coach. You are given move-classification "
    "statistics that were already computed by the Stockfish chess engine -- you did "
    "not calculate these yourself and must treat them as ground truth. Your only job "
    "is to turn these statistics into a short, encouraging, specific game recap for "
    "the player. Do not invent chess facts, evaluations, or moves beyond what is given. "
    "Keep it to 3-5 short paragraphs. Use plain language, avoid excessive chess jargon, "
    "and end with one concrete, actionable tip."
)

SYSTEM_PROMPT_PATTERNS = (
    "You are a supportive, concise chess coach. You are given aggregated move-classification "
    "statistics across several of a player's recent games, already computed by the Stockfish "
    "chess engine -- treat these as ground truth and do not invent additional chess facts. "
    "Your job is to identify the most useful recurring pattern (e.g. a game phase where "
    "mistakes cluster) and phrase it as constructive, encouraging coaching advice. Keep it to "
    "3-5 short paragraphs and end with one concrete, actionable practice suggestion."
)


def summarize_single_game(
    moves: list[dict],
    player_side: str,
    opening: dict | None = None,
    headers: dict | None = None,
    app_config: dict | None = None,
) -> dict:
    stats = compute_single_game_stats(moves, player_side)
    if stats["total_moves_played"] == 0:
        raise ValueError("No moves were found for the specified player side.")

    opening_desc = ""
    if opening and opening.get("name"):
        opening_desc = f"Opening played: {opening['name']}" + (f" ({opening['eco']})" if opening.get("eco") else "")

    prompt = (
        f"Player side: {player_side}\n"
        f"{opening_desc}\n"
        f"Total moves played by this side: {stats['total_moves_played']}\n"
        f"Move classification counts: {stats['classification_counts']}\n"
        f"Breakdown by game phase (opening/middlegame/endgame): {stats['phase_breakdown']}\n"
        f"Worst moments (Stockfish-identified mistakes/blunders), with the engine's preferred "
        f"alternative for each: {stats['worst_moments']}\n\n"
        "Write the game recap now."
    )

    narrative = _call_gemini(SYSTEM_PROMPT_GAME, prompt, app_config=app_config)
    return {"stats": stats, "summary": narrative}


SYSTEM_PROMPT_MOVE = (
    "You are an encouraging, insightful chess coach providing feedback on a single move. "
    "You are given move details, the evaluation before and after the move, Stockfish's move classification, "
    "and Stockfish's suggested best move alternative (if any). Do not invent chess facts or dispute Stockfish's evaluation. "
    "Provide a concise, 2-3 sentence coaching explanation of why this move was good or bad, what tactical/positional "
    "idea was involved, and what the player should learn from this move. Keep it natural, clear, and actionable."
)


def comment_on_move(
    move_data: dict,
    app_config: dict | None = None,
) -> dict:
    """
    Generate natural-language coaching commentary for a single analyzed move.

    `move_data` should contain:
    - move_san (str)
    - ply_number (int, optional)
    - classification (str, e.g. "Blunder", "Mistake", "Best", etc.)
    - eval_cp_before / eval_cp_after (int, optional)
    - eval_mate_before / eval_mate_after (int, optional)
    - best_move_san (str, optional)
    - fen_before (str, optional)
    """
    move_san = move_data.get("move_san", "Move")
    ply_number = move_data.get("ply_number", 1)
    classification = move_data.get("classification", "Unclassified")
    best_move_san = move_data.get("best_move_san")
    eval_before = move_data.get("eval_cp_before")
    eval_after = move_data.get("eval_cp_after")

    eval_str_before = f"{eval_before / 100:+.2f}" if eval_before is not None else "N/A"
    eval_str_after = f"{eval_after / 100:+.2f}" if eval_after is not None else "N/A"

    prompt_parts = [
        f"Ply number: {ply_number}",
        f"Move played: {move_san}",
        f"Stockfish classification: {classification}",
        f"Evaluation before move: {eval_str_before}",
        f"Evaluation after move: {eval_str_after}",
    ]
    if best_move_san and best_move_san != move_san:
        prompt_parts.append(f"Stockfish preferred alternative: {best_move_san}")

    prompt = "\n".join(prompt_parts) + "\n\nProvide the move coaching explanation now."

    comment = _call_gemini(SYSTEM_PROMPT_MOVE, prompt, app_config=app_config, max_tokens=250)
    return {
        "ply_number": ply_number,
        "move_san": move_san,
        "classification": classification,
        "best_move_san": best_move_san,
        "comment": comment,
    }


SYSTEM_PROMPT_SUGGEST = (
    "You are a friendly, encouraging chess companion having a warm conversation with the player. "
    "You are given the position's turn-to-move, Stockfish's top recommended move, and its evaluation. "
    "Your job is to speak in a friendly, conversational tone directly to the user (for example: "
    "\"This could be a better move Re4\", \"How about trying Re4 here?\", or \"Re4 looks like a great move in this position!\"). "
    "NEVER use mechanical or robotic phrases like \"Stockfish suggests\" or \"Stockfish's top move is\". "
    "Write exactly ONE short, natural, friendly sentence suggesting that move."
)


def suggest_move(
    fen: str,
    best_move_san: str,
    turn: str,
    eval_cp: int | None = None,
    eval_mate: int | None = None,
    app_config: dict | None = None,
) -> dict:
    """
    Generate a single natural-language sentence narrating Stockfish's top move
    for the current (not-yet-played) position, e.g. to caption a live board.
    The move itself and its evaluation come entirely from `analysis_service`
    (Stockfish) -- the LLM only phrases the sentence.
    """
    if not best_move_san:
        raise ValueError("A 'best_move_san' is required to suggest a move.")

    eval_str = "N/A"
    if eval_mate is not None:
        eval_str = f"mate in {abs(eval_mate)}"
    elif eval_cp is not None:
        eval_str = f"{eval_cp / 100:+.2f}"

    prompt = (
        f"Side to move: {turn}\n"
        f"Recommended move: {best_move_san}\n"
        f"Evaluation after this move: {eval_str}\n\n"
        "Write the one-sentence friendly conversational suggestion now."
    )

    try:
        sentence = _call_gemini(SYSTEM_PROMPT_SUGGEST, prompt, app_config=app_config, max_tokens=60)
    except AIUnavailableError:
        sentence = f"This could be a better move {best_move_san}."

    return {"fen": fen, "best_move_san": best_move_san, "suggestion": sentence}



def summarize_patterns(games: list[dict], app_config: dict | None = None) -> dict:
    stats = compute_pattern_stats(games)
    if stats["games_analyzed"] == 0:
        raise ValueError(
            "No reviewed games were found. Run a Game Review on at least one saved game first."
        )

    prompt = (
        f"Games analyzed: {stats['games_analyzed']}\n"
        f"Total moves analyzed: {stats['total_moves_analyzed']}\n"
        f"Overall move classification counts: {stats['classification_counts']}\n"
        f"Breakdown by game phase (opening/middlegame/endgame): {stats['phase_breakdown']}\n"
        f"Phase with the most mistakes/blunders: {stats['worst_phase']}\n\n"
        "Write the coaching pattern summary now."
    )

    narrative = _call_gemini(SYSTEM_PROMPT_PATTERNS, prompt, app_config=app_config)
    return {"stats": stats, "summary": narrative}

