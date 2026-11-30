"""
Accuracy Service
================

Implements a deterministic, mathematically grounded chess accuracy calculation
based on the standard win-probability model and exponential accuracy curve.

Win Probability Model
---------------------
Engine evaluations (centipawns / forced mate) are mapped to a winning probability
between 0% and 100% from the mover's perspective:

    Win%(cp) = 100.0 / (1 + exp(-0.00368208 * cp))

For forced mate:
    eval_mate > 0: Win% = 100.0% (imminent win)
    eval_mate < 0: Win% = 0.0%   (imminent loss)
    eval_mate == 0: Win% = 100.0% (terminal checkmate delivered by the mover)

Move Accuracy:
    delta_w = max(0.0, Win%(before) - Win%(after))
    accuracy = 103.1668 * exp(-0.04354 * delta_w) - 3.1669
    accuracy = clamp(accuracy, 0.0, 100.0)

    - delta_w == 0 (best or improving move): accuracy = 100.0%
    - Small inaccuracy (e.g. 20-30 cp loss): accuracy ~ 88-92%
    - Inaccuracy (e.g. 50-80 cp loss): accuracy ~ 70-80%
    - Mistake (e.g. 150-200 cp loss): accuracy ~ 40-55%
    - Blunder (e.g. losing piece or mate swing): accuracy ~ 0-25%

Special Move Rules:
- "Book Move": Evaluated at 100.0% accuracy (following established opening theory).
- "Forced Move": Evaluated at 100.0% accuracy (no other legal option existed).
- Moves missing engine evaluations: Excluded from average calculation.
"""

from __future__ import annotations

import math
from typing import Any

from app.config import classification_config as cls_cfg
from app.utils.chess_utils import is_white_move_from_move
from app.utils.eval_utils import checkmate_winner_from_fen

# Standard logistic scaling factor for centipawns to win percentage
WIN_PROB_K = 0.00368208

# Maximum centipawn loss per move considered when aggregating game-level ACPL.
# Prevents single mate blunders (e.g. +M2 -> -M1 = 5,970 cp) from skewing game ACPL.
MAX_CPL_PER_MOVE = cls_cfg.ACPL_MAX_MOVE_LOSS


def win_percent(eval_cp: int | None, eval_mate: int | None, is_terminal_loss: bool = False) -> float:
    """
    Calculate the win percentage (0.0 to 100.0) from a centipawn or mate score,
    already normalized to the mover's perspective.
    """
    if is_terminal_loss:
        return 0.0

    if eval_mate is not None:
        if eval_mate > 0:
            return 100.0
        elif eval_mate < 0:
            return 0.0
        else:
            # eval_mate == 0 represents terminal checkmate delivered by the mover
            return 100.0

    if eval_cp is None or (isinstance(eval_cp, float) and math.isnan(eval_cp)):
        return 50.0

    try:
        exponent = -WIN_PROB_K * eval_cp
        if exponent > 50.0:
            return 0.0
        if exponent < -50.0:
            return 100.0
        return 100.0 / (1.0 + math.exp(exponent))
    except (OverflowError, ValueError):
        return 100.0 if eval_cp > 0 else 0.0


def win_probability(eval_cp: int | None, eval_mate: int | None, is_terminal_loss: bool = False) -> float:
    """
    Calculate the win probability (0.0 to 1.0) from a centipawn or mate score,
    normalized to the mover's perspective. Provided for backwards compatibility.
    """
    return win_percent(eval_cp, eval_mate, is_terminal_loss=is_terminal_loss) / 100.0


def calculate_move_accuracy(
    cp_before_mover: int | None,
    mate_before_mover: int | None,
    cp_after_mover: int | None,
    mate_after_mover: int | None,
    classification: str | None = None,
) -> float | None:
    """
    Calculate the accuracy percentage (0.0 to 100.0) for a single move.
    All evaluations must be from the perspective of the player making the move.
    Returns None if evaluations are missing and move cannot be scored.
    """
    if classification in ("Book Move", "Forced Move", "Best", "Great Move", "Brilliant"):
        return 100.0

    if cp_before_mover is None and mate_before_mover is None:
        return None
    if cp_after_mover is None and mate_after_mover is None:
        return None
    if isinstance(cp_before_mover, float) and math.isnan(cp_before_mover):
        return None
    if isinstance(cp_after_mover, float) and math.isnan(cp_after_mover):
        return None

    w_before = win_percent(cp_before_mover, mate_before_mover)
    w_after = win_percent(cp_after_mover, mate_after_mover)
    if math.isnan(w_before) or math.isnan(w_after):
        return None

    # Win-percentage loss (0 to 100)
    delta_w = max(0.0, w_before - w_after)

    # Standard exponential accuracy curve:
    # 103.1668 * exp(-0.04354 * delta_w) - 3.1669
    accuracy = 103.1668 * math.exp(-0.04354 * delta_w) - 3.1669
    return max(0.0, min(100.0, round(accuracy, 1)))


def calculate_centipawn_loss(
    cp_before_mover: int | None,
    mate_before_mover: int | None,
    cp_after_mover: int | None,
    mate_after_mover: int | None,
) -> int | None:
    """
    Calculate centipawn loss from the mover's perspective.
    Handles mate-to-mate and mate-to-cp transitions cleanly without
    producing absurd negative or billion-centipawn numbers.
    """
    if cp_before_mover is None and mate_before_mover is None:
        return None
    if cp_after_mover is None and mate_after_mover is None:
        return None

    def to_effective_cp(cp: int | None, mate: int | None) -> int:
        if mate is not None:
            if mate > 0:
                return 3000 - min(abs(mate) * 10, 500)
            elif mate < 0:
                return -3000 + min(abs(mate) * 10, 500)
            else:
                # mate == 0: checkmate delivered by mover
                return 3000
        return max(-3000, min(3000, cp or 0))

    eff_before = to_effective_cp(cp_before_mover, mate_before_mover)
    eff_after = to_effective_cp(cp_after_mover, mate_after_mover)

    loss = eff_before - eff_after
    return max(0, loss)


def normalize_eval_for_ply(
    eval_cp: int | None,
    eval_mate: int | None,
    is_white_move: bool,
) -> tuple[int | None, int | None]:
    """
    Database evaluations are stored from White's perspective.
    Convert to the perspective of the mover (White or Black).
    """
    if is_white_move:
        return eval_cp, eval_mate
    norm_cp = -eval_cp if eval_cp is not None else None
    norm_mate = -eval_mate if eval_mate is not None else None
    return norm_cp, norm_mate


def _white_win_percent(
    eval_cp_w: int | None,
    eval_mate_w: int | None,
    fen_after: str | None = None,
    is_white_move: bool | None = None,
) -> float | None:
    """Convert a White-perspective evaluation to White's win% (0..100)."""
    if eval_mate_w is not None:
        if eval_mate_w > 0:
            return cls_cfg.MATE_WIN_CAP
        if eval_mate_w < 0:
            return cls_cfg.MATE_LOSS_FLOOR
        winner = checkmate_winner_from_fen(fen_after) if fen_after else None
        if winner == "white":
            return 100.0
        if winner == "black":
            return 0.0
        if is_white_move is not None:
            return 100.0 if is_white_move else 0.0
        return 100.0
    if eval_cp_w is None or (isinstance(eval_cp_w, float) and math.isnan(eval_cp_w)):
        return None
    return win_percent(eval_cp_w, None)


def _window_volatility_weight(win_seq: list[float | None], seq_end_idx: int, window_size: int) -> float:
    """
    Compute population standard deviation over the sliding window ending at
    `seq_end_idx` (inclusive) in `win_seq`, clamped to [ACC_WEIGHT_MIN, ACC_WEIGHT_MAX].
    """
    start = max(0, seq_end_idx - window_size + 1)
    vals = [v for v in win_seq[start : seq_end_idx + 1] if v is not None]
    if len(vals) < 2:
        return cls_cfg.ACC_WEIGHT_MIN
    mean = sum(vals) / len(vals)
    variance = sum((x - mean) ** 2 for x in vals) / len(vals)
    stdev = math.sqrt(variance)
    return max(cls_cfg.ACC_WEIGHT_MIN, min(cls_cfg.ACC_WEIGHT_MAX, stdev))


EXCLUDED_ACCURACY_CLASSIFICATIONS = {"Book Move", "Forced Move"}


def calculate_game_accuracies(moves: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Calculate Lichess-style volatility-weighted + harmonic-mean accuracy and ACPL
    for both White and Black from a list of move dictionaries.

    Book Move and Forced Move are excluded from both accuracy and ACPL averages.
    If a side has no counted moves, its accuracy and acpl are None.
    """
    # Filter out malformed moves with missing/non-integer ply_number without fabricating side-to-move
    valid_moves = [
        m for m in moves
        if isinstance(m.get("ply_number"), int) and not isinstance(m.get("ply_number"), bool)
    ]

    # Sort moves by ply
    sorted_moves = sorted(valid_moves, key=lambda m: m["ply_number"])
    if not sorted_moves:
        return {
            "white": {"accuracy": None, "moves_analyzed": 0, "acpl": None},
            "black": {"accuracy": None, "moves_analyzed": 0, "acpl": None},
        }

    prev_eval_cp: int | None = 0
    prev_eval_mate: int | None = None
    prev_ply: int | None = 0

    win_seq: list[float | None] = []
    per_move_records: list[tuple[bool, float | None, int | None, str | None]] = []

    for idx, move in enumerate(sorted_moves):
        ply = move["ply_number"]
        is_white = is_white_move_from_move(move)
        cls = move.get("classification")

        eval_after_w_cp = move.get("eval_cp")
        eval_after_w_mate = move.get("eval_mate")

        # Before eval: prefer explicit eval_*_before; otherwise chain from immediately preceding ply.
        # For the first move with NULL before-eval, evaluate the starting position once with the engine.
        if move.get("eval_cp_before") is not None or move.get("eval_mate_before") is not None:
            eval_before_w_cp = move.get("eval_cp_before")
            eval_before_w_mate = move.get("eval_mate_before")
        elif idx == 0:
            eval_before_w_cp = 0
            eval_before_w_mate = None
            start_fen = move.get("fen_before")
            if start_fen:
                try:
                    from app.services.engine_service import engine_service

                    lines = engine_service.analyze_fen(start_fen, multipv=1)
                    if lines:
                        eval_before_w_cp = lines[0].eval_cp
                        eval_before_w_mate = lines[0].eval_mate
                except Exception:
                    eval_before_w_cp = 0
                    eval_before_w_mate = None
        elif prev_ply is not None and ply == prev_ply + 1:
            eval_before_w_cp = prev_eval_cp
            eval_before_w_mate = prev_eval_mate
        else:
            eval_before_w_cp = None
            eval_before_w_mate = None

        if idx == 0:
            win_seq.append(_white_win_percent(eval_before_w_cp, eval_before_w_mate))

        win_seq.append(
            _white_win_percent(
                eval_after_w_cp,
                eval_after_w_mate,
                fen_after=move.get("fen_after"),
                is_white_move=is_white,
            )
        )

        # Convert both to mover's perspective
        cp_before, mate_before = normalize_eval_for_ply(eval_before_w_cp, eval_before_w_mate, is_white)
        cp_after, mate_after = normalize_eval_for_ply(eval_after_w_cp, eval_after_w_mate, is_white)

        acc = calculate_move_accuracy(
            cp_before, mate_before, cp_after, mate_after,
            classification=cls,
        )
        cpl = calculate_centipawn_loss(cp_before, mate_before, cp_after, mate_after)
        capped_cpl = min(cpl, MAX_CPL_PER_MOVE) if cpl is not None else None

        per_move_records.append((is_white, acc, capped_cpl, cls))

        prev_eval_cp = eval_after_w_cp
        prev_eval_mate = eval_after_w_mate
        prev_ply = ply

    num_plies = len(sorted_moves)
    window_size = max(
        cls_cfg.ACC_WINDOW_MIN,
        min(cls_cfg.ACC_WINDOW_MAX, num_plies // 10),
    )

    white_pairs: list[tuple[float, float]] = []
    black_pairs: list[tuple[float, float]] = []
    white_cpl: list[int] = []
    black_cpl: list[int] = []

    for k, (is_white, acc, capped_cpl, cls) in enumerate(per_move_records):
        if cls in EXCLUDED_ACCURACY_CLASSIFICATIONS:
            continue

        weight = _window_volatility_weight(win_seq, k + 1, window_size)

        if acc is not None:
            if is_white:
                white_pairs.append((weight, acc))
            else:
                black_pairs.append((weight, acc))

        if capped_cpl is not None:
            if is_white:
                white_cpl.append(capped_cpl)
            else:
                black_cpl.append(capped_cpl)

    def _aggregate(pairs: list[tuple[float, float]]) -> float | None:
        if not pairs:
            return None
        total_w = sum(w for w, _ in pairs)
        weighted_mean = sum(w * a for w, a in pairs) / total_w
        harmonic_mean = len(pairs) / sum(
            1.0 / max(a, cls_cfg.ACC_HARMONIC_FLOOR) for _, a in pairs
        )
        return round((weighted_mean + harmonic_mean) / 2.0, 1)

    white_avg = _aggregate(white_pairs)
    black_avg = _aggregate(black_pairs)

    white_acpl = round(sum(white_cpl) / len(white_cpl), 1) if white_cpl else None
    black_acpl = round(sum(black_cpl) / len(black_cpl), 1) if black_cpl else None

    return {
        "white": {
            "accuracy": white_avg,
            "moves_analyzed": len(white_pairs),
            "acpl": white_acpl,
        },
        "black": {
            "accuracy": black_avg,
            "moves_analyzed": len(black_pairs),
            "acpl": black_acpl,
        },
    }
