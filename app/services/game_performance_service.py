"""
Game Performance Service
========================

Analyzes an individual chess game to produce a comprehensive performance report:
- Overall White and Black estimated accuracies and classification distributions
- Phase-by-phase analysis (Opening, Middlegame, Endgame) using position & material
  detection rules
- Critical turning points and significant moments based on engine swing and classification
- Integrated with deterministic accuracy metrics and Stockfish evaluations
"""

from __future__ import annotations

from typing import Any
import chess

from app.services.accuracy_service import (
    EXCLUDED_ACCURACY_CLASSIFICATIONS,
    MAX_CPL_PER_MOVE,
    calculate_game_accuracies,
    calculate_move_accuracy,
    calculate_centipawn_loss,
    normalize_eval_for_ply,
)
from app.utils.chess_utils import is_white_move_from_move


# Piece values used for non-pawn material calculation in endgame detection
NON_PAWN_VALUES = {
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}


def detect_position_phase(board: chess.Board, ply_number: int) -> str:
    """
    Detect the game phase for a given position based on position, material,
    and sequence:

    - Endgame:
      1. Both queens are off the board, OR
      2. Non-pawn material for both sides is <= 13 points each (e.g. Queen + minor or R+R).
    - Opening:
      - Ply <= 20 AND not endgame AND at least 2 minor pieces on their back-rank starting squares (b1, c1, f1, g1, b8, c8, f8, g8).
    - Middlegame:
      - All positions between Opening and Endgame.
    """
    # Material counts
    white_queens = len(board.pieces(chess.QUEEN, chess.WHITE))
    black_queens = len(board.pieces(chess.QUEEN, chess.BLACK))

    white_non_pawn = sum(
        val * len(board.pieces(pt, chess.WHITE)) for pt, val in NON_PAWN_VALUES.items()
    )
    black_non_pawn = sum(
        val * len(board.pieces(pt, chess.BLACK)) for pt, val in NON_PAWN_VALUES.items()
    )

    is_endgame = (white_queens == 0 and black_queens == 0) or (
        white_non_pawn <= 13 and black_non_pawn <= 13
    )
    if is_endgame:
        return "endgame"

    if ply_number is not None and ply_number <= 20:
        # Check back-rank minor-piece presence for opening (knights/bishops of matching color)
        minor_types = (chess.KNIGHT, chess.BISHOP)
        white_backrank_minors = sum(
            1
            for sq in (chess.B1, chess.C1, chess.F1, chess.G1)
            if (p := board.piece_at(sq)) is not None
            and p.color == chess.WHITE
            and p.piece_type in minor_types
        )
        black_backrank_minors = sum(
            1
            for sq in (chess.B8, chess.C8, chess.F8, chess.G8)
            if (p := board.piece_at(sq)) is not None
            and p.color == chess.BLACK
            and p.piece_type in minor_types
        )
        if white_backrank_minors + black_backrank_minors >= 2:
            return "opening"

    return "middlegame"


def assign_move_phases(moves: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Annotate each move with its detected phase ('opening', 'middlegame', 'endgame'),
    and ensure eval_cp_before / eval_mate_before are populated from sequential ply history.
    """
    sorted_moves = sorted(
        moves,
        key=lambda m: m["ply_number"] if isinstance(m.get("ply_number"), int) and not isinstance(m.get("ply_number"), bool) else 0,
    )
    annotated = []
    current_phase = "opening"
    prev_eval_cp = 0
    prev_eval_mate = None

    for m in sorted_moves:
        raw_ply = m.get("ply_number")
        ply = raw_ply if isinstance(raw_ply, int) and not isinstance(raw_ply, bool) else None
        fen_before = m.get("fen_before")
        if fen_before:
            try:
                board = chess.Board(fen_before)
                current_phase = detect_position_phase(board, ply)
            except Exception:
                # Fallback to heuristic ply count if FEN is corrupt
                if ply is None:
                    current_phase = "middlegame"
                elif ply <= 20:
                    current_phase = "opening"
                elif ply <= 40:
                    current_phase = "middlegame"
                else:
                    current_phase = "endgame"
        else:
            if ply is None:
                current_phase = "middlegame"
            elif ply <= 20:
                current_phase = "opening"
            elif ply <= 40:
                current_phase = "middlegame"
            else:
                current_phase = "endgame"

        m_copy = dict(m)
        m_copy["phase"] = current_phase

        if m_copy.get("eval_cp_before") is None and m_copy.get("eval_mate_before") is None:
            m_copy["eval_cp_before"] = prev_eval_cp
            m_copy["eval_mate_before"] = prev_eval_mate

        prev_eval_cp = m_copy.get("eval_cp")
        prev_eval_mate = m_copy.get("eval_mate")
        annotated.append(m_copy)

    return annotated


def identify_critical_moments(moves: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Identify critical turning points in the game.
    A moment is critical if:
    1. The evaluation swung by >= 150 centipawns or changed forced-mate sign, OR
    2. The move was classified as a Blunder, Mistake, or Miss AND caused a significant loss (>= 100 cp).
    """
    critical_moments = []
    valid_moves = [
        m for m in moves
        if isinstance(m.get("ply_number"), int) and not isinstance(m.get("ply_number"), bool)
    ]
    sorted_moves = sorted(valid_moves, key=lambda m: m["ply_number"])

    prev_eval_cp: int | None = 0
    prev_eval_mate: int | None = None
    prev_ply: int | None = 0

    for m in sorted_moves:
        ply = m["ply_number"]
        is_white = is_white_move_from_move(m)
        classification = m.get("classification")

        eval_after_cp = m.get("eval_cp")
        eval_after_mate = m.get("eval_mate")

        if m.get("eval_cp_before") is not None or m.get("eval_mate_before") is not None:
            eval_before_cp = m.get("eval_cp_before")
            eval_before_mate = m.get("eval_mate_before")
        elif prev_ply is not None and ply == prev_ply + 1:
            eval_before_cp = prev_eval_cp
            eval_before_mate = prev_eval_mate
        else:
            eval_before_cp = None
            eval_before_mate = None

        cp_before_mover, mate_before_mover = normalize_eval_for_ply(eval_before_cp, eval_before_mate, is_white)
        cp_after_mover, mate_after_mover = normalize_eval_for_ply(eval_after_cp, eval_after_mate, is_white)

        cpl = calculate_centipawn_loss(cp_before_mover, mate_before_mover, cp_after_mover, mate_after_mover) or 0

        # Detect swing or mate flip
        is_large_swing = cpl >= 150
        is_game_altering_blunder = classification in ("Blunder", "Mistake", "Miss", "Missed win", "Missed Win") and cpl >= 100

        # Mate transition (e.g. lost mate or allowed mate; mate_after_mover == 0 means mover delivered checkmate)
        is_mate_swing = False
        if mate_before_mover is not None and mate_before_mover > 0 and (mate_after_mover is None or mate_after_mover < 0):
            is_mate_swing = True
        elif mate_after_mover is not None and mate_after_mover < 0 and (mate_before_mover is None or mate_before_mover >= 0):
            is_mate_swing = True

        if is_large_swing or is_game_altering_blunder or is_mate_swing:
            move_num = (ply + 1) // 2
            critical_moments.append({
                "ply_number": ply,
                "move_number": move_num,
                "player": "White" if is_white else "Black",
                "move_san": m.get("move_san", ""),
                "move_uci": m.get("move_uci", ""),
                "classification": classification or "Unclassified",
                "eval_before_cp": eval_before_cp,
                "eval_before_mate": eval_before_mate,
                "eval_after_cp": eval_after_cp,
                "eval_after_mate": eval_after_mate,
                "centipawn_loss": cpl,
                "best_move_uci": m.get("best_move_uci"),
                "best_move_san": m.get("best_move_san"),
                "fen_before": m.get("fen_before"),
                "fen_after": m.get("fen_after"),
            })

        prev_eval_cp = eval_after_cp
        prev_eval_mate = eval_after_mate
        prev_ply = ply

    return critical_moments


def compute_phase_metrics(
    moves: list[dict[str, Any]],
    target_player: str | None = None,
) -> dict[str, Any]:
    """
    Calculate accuracy, classification counts, and centipawn loss for each phase.
    If target_player is specified ('white' or 'black'), filters to only that player's moves.
    """
    phases = ["opening", "middlegame", "endgame"]
    result: dict[str, Any] = {}

    # Ensure before-evals are populated on copies before slicing by phase
    sorted_all = sorted(
        [
            dict(m) for m in moves
            if isinstance(m.get("ply_number"), int) and not isinstance(m.get("ply_number"), bool)
        ],
        key=lambda m: m["ply_number"],
    )
    prev_cp: int | None = 0
    prev_mate: int | None = None
    prev_ply_num: int | None = 0
    for idx_m, m in enumerate(sorted_all):
        ply_m = m["ply_number"]
        if m.get("eval_cp_before") is None and m.get("eval_mate_before") is None:
            if idx_m == 0:
                m["eval_cp_before"] = 0
                m["eval_mate_before"] = None
            elif prev_ply_num is not None and ply_m == prev_ply_num + 1:
                m["eval_cp_before"] = prev_cp
                m["eval_mate_before"] = prev_mate
        prev_cp = m.get("eval_cp")
        prev_mate = m.get("eval_mate")
        prev_ply_num = ply_m

    for phase in phases:
        phase_moves = [m for m in sorted_all if m.get("phase") == phase]
        if target_player:
            if target_player.lower() == "white":
                phase_moves = [m for m in phase_moves if is_white_move_from_move(m)]
            else:
                phase_moves = [m for m in phase_moves if not is_white_move_from_move(m)]

        # Tally classifications
        classifications: dict[str, int] = {
            "Brilliant": 0, "Great Move": 0, "Best": 0, "Excellent": 0, "Good": 0,
            "Book Move": 0, "Inaccuracy": 0, "Mistake": 0, "Miss": 0, "Blunder": 0, "Forced Move": 0,
        }
        for m in phase_moves:
            cls = m.get("classification")
            if cls:
                norm_cls = "Miss" if cls.lower() in ("miss", "missed win") else cls
                if norm_cls in classifications:
                    classifications[norm_cls] += 1

        phase_acc_res = calculate_game_accuracies(phase_moves)
        if target_player:
            side_key = "white" if target_player.lower() == "white" else "black"
            avg_acc = phase_acc_res[side_key]["accuracy"]
            avg_cpl = phase_acc_res[side_key]["acpl"]
        else:
            accs = [s["accuracy"] for s in (phase_acc_res["white"], phase_acc_res["black"]) if s["accuracy"] is not None]
            cpls = [s["acpl"] for s in (phase_acc_res["white"], phase_acc_res["black"]) if s["acpl"] is not None]
            avg_acc = round(sum(accs) / len(accs), 1) if accs else None
            avg_cpl = round(sum(cpls) / len(cpls), 1) if cpls else None

        moves_count = len(phase_moves)

        result[phase] = {
            "moves_analyzed": moves_count,
            "accuracy": avg_acc,
            "avg_cpl": avg_cpl,
            "best_moves": classifications["Best"] + classifications["Great Move"] + classifications["Brilliant"],
            "inaccuracies": classifications["Inaccuracy"],
            "mistakes": classifications["Mistake"],
            "blunders": classifications["Blunder"],
            "classifications": classifications,
        }

    # Determine strongest and weakest phases if sufficient data (>= 3 moves each)
    comparable_phases = [
        (phase, data["accuracy"])
        for phase, data in result.items()
        if data["moves_analyzed"] >= 3 and data["accuracy"] is not None
    ]

    if len(comparable_phases) >= 2:
        strongest = max(comparable_phases, key=lambda x: x[1])[0]
        weakest = min(comparable_phases, key=lambda x: x[1])[0]
        if strongest == weakest:
            weakest = None
    else:
        strongest = None
        weakest = None

    result["summary"] = {
        "strongest_phase": strongest,
        "weakest_phase": weakest,
    }

    return result


def compute_player_skills(
    moves: list[dict[str, Any]],
    target_player: str,
    phase_metrics: dict[str, Any],
    overall_accuracy: float | None,
) -> dict[str, Any]:
    """
    Calculate verifiable skill performance metrics based on deterministic move data:

    1. Accuracy:
       The unweighted arithmetic mean of win-probability move accuracies across the game (0.0 to 100.0%).
    2. Opening Performance:
       Average accuracy of all moves played in the opening phase (ply <= 20).
    3. Endgame Performance:
       Average accuracy of moves in the endgame phase (material <= 13 or no queens).
    4. Tactical Performance:
       Calculated from blunder, missed win, mistake, and inaccuracy frequency across classified/evaluated
       tactical-choice moves (excluding Book Move and Forced Move):
           Tactics = max(0.0, min(100.0, round(
               100.0 - (blunders * 22.0 + missed_wins * 18.0 + mistakes * 10.0 + inaccuracies * 3.5)
               / max(1, total_moves) * 10.0, 1
           )))
    5. Consistency:
       Statistical measure of performance stability across moves, derived from the inverse
       standard deviation of move accuracy values and capped at mean move accuracy:
           std_dev = sqrt(sum((acc - mean_acc)^2) / N)
           Consistency = round(min(mean_acc, max(0.0, 100.0 - (std_dev * 1.5))), 1)
    """
    import math

    player_moves = [
        m for m in moves
        if isinstance(m.get("ply_number"), int)
        and not isinstance(m.get("ply_number"), bool)
        and (is_white_move_from_move(m) if target_player.lower() == "white" else not is_white_move_from_move(m))
    ]

    move_accs: list[float] = []
    blunder_count = 0
    mistake_count = 0
    missed_win_count = 0
    inaccuracy_count = 0

    for m in player_moves:
        cls_str = (m.get("classification") or "").lower()
        if cls_str == "blunder":
            blunder_count += 1
        elif cls_str == "mistake":
            mistake_count += 1
        elif cls_str in ("miss", "missed win") or "missed" in cls_str:
            missed_win_count += 1
        elif cls_str == "inaccuracy":
            inaccuracy_count += 1

        eval_cp_after = m.get("eval_cp")
        eval_mate_after = m.get("eval_mate")
        eval_cp_before = m.get("eval_cp_before")
        eval_mate_before = m.get("eval_mate_before")
        is_w = is_white_move_from_move(m)

        cp_before_mover, mate_before_mover = normalize_eval_for_ply(eval_cp_before, eval_mate_before, is_w)
        cp_after_mover, mate_after_mover = normalize_eval_for_ply(eval_cp_after, eval_mate_after, is_w)
        if m.get("classification") not in EXCLUDED_ACCURACY_CLASSIFICATIONS:
            acc = calculate_move_accuracy(cp_before_mover, mate_before_mover, cp_after_mover, mate_after_mover, classification=m.get("classification"))
            if acc is not None:
                move_accs.append(acc)

    # 1. Overall Accuracy
    accuracy_score = overall_accuracy

    # 2. Opening Performance
    opening_acc = phase_metrics.get("opening", {}).get("accuracy")

    # 3. Endgame Performance
    endgame_data = phase_metrics.get("endgame", {})
    endgame_moves = endgame_data.get("moves_analyzed", 0)
    endgame_acc = endgame_data.get("accuracy") if endgame_moves >= 2 else None

    # 4. Tactical Performance (exclude Book Move and Forced Move from tactical-choice denominator)
    classified_moves = [
        m for m in player_moves
        if m.get("classification") not in ("Book Move", "Forced Move")
        and (m.get("classification") or m.get("eval_cp") is not None or m.get("eval_mate") is not None)
    ]
    if classified_moves:
        penalty = (blunder_count * 22.0 + missed_win_count * 18.0 + mistake_count * 10.0 + inaccuracy_count * 3.5) / max(1, len(classified_moves)) * 10.0
        tactics_score = max(0.0, min(100.0, round(100.0 - penalty, 1)))
    else:
        tactics_score = None

    # 5. Consistency (accuracy-capped dispersion so repeated blunders cannot score 100%)
    if len(move_accs) >= 3:
        mean_acc = sum(move_accs) / len(move_accs)
        variance = sum((x - mean_acc) ** 2 for x in move_accs) / len(move_accs)
        std_dev = math.sqrt(variance)
        consistency_score = max(
            0.0, min(100.0, round(min(mean_acc, max(0.0, 100.0 - (std_dev * 1.5))), 1))
        )
    elif len(move_accs) > 0:
        consistency_score = round(sum(move_accs) / len(move_accs), 1)
    else:
        consistency_score = None

    # Performance assessment and practice recommendation
    skill_candidates = []
    if accuracy_score is not None:
        skill_candidates.append(("Accuracy", accuracy_score))
    if opening_acc is not None:
        skill_candidates.append(("Opening", opening_acc))
    if endgame_acc is not None:
        skill_candidates.append(("Endgame", endgame_acc))
    if tactics_score is not None:
        skill_candidates.append(("Tactics", tactics_score))
    if consistency_score is not None:
        skill_candidates.append(("Consistency", consistency_score))

    if skill_candidates:
        strongest = max(skill_candidates, key=lambda x: x[1])
        weakest = min(skill_candidates, key=lambda x: x[1])
        if weakest[1] < 70.0:
            practice_area = f"{weakest[0]} ({weakest[1]}%) needs focused practice."
        elif weakest[1] < 85.0:
            practice_area = f"Keep polishing your {weakest[0].lower()} play."
        else:
            practice_area = "Outstanding performance across all phases."
        summary_text = f"Strongest area: {strongest[0]} ({strongest[1]}%). {practice_area}"
    else:
        summary_text = "Insufficient move data to evaluate skills."
        practice_area = "Analyze more moves to generate skill recommendations."

    return {
        "accuracy": accuracy_score,
        "opening": opening_acc,
        "endgame": endgame_acc,
        "tactics": tactics_score,
        "consistency": consistency_score,
        "summary": summary_text,
        "practice_area": practice_area,
    }


def generate_game_performance_report(
    game_dict: dict[str, Any],
    moves: list[dict[str, Any]],
    perspective_side: str | None = None,
) -> dict[str, Any]:
    """
    Generate the complete Game Performance Report payload.
    """
    # 1. Annotate moves with phases
    annotated_moves = assign_move_phases(moves)

    # 2. Overall White and Black accuracies
    accuracies = calculate_game_accuracies(annotated_moves)

    # 3. Classifications breakdown per player
    white_classes: dict[str, int] = {
        "Brilliant": 0, "Great Move": 0, "Best": 0, "Excellent": 0, "Good": 0,
        "Book Move": 0, "Inaccuracy": 0, "Mistake": 0, "Miss": 0, "Blunder": 0, "Forced Move": 0,
    }
    black_classes: dict[str, int] = dict(white_classes)

    for m in annotated_moves:
        ply = m.get("ply_number")
        if not isinstance(ply, int) or isinstance(ply, bool):
            continue
        cls = m.get("classification")
        if cls:
            norm_cls = "Miss" if cls.lower() in ("miss", "missed win") else cls
            target_dict = white_classes if is_white_move_from_move(m) else black_classes
            if norm_cls in target_dict:
                target_dict[norm_cls] += 1
            else:
                target_dict[norm_cls] = 1

    # 4. Phase analysis
    white_phase_metrics = compute_phase_metrics(annotated_moves, target_player="white")
    black_phase_metrics = compute_phase_metrics(annotated_moves, target_player="black")
    overall_phase_metrics = compute_phase_metrics(annotated_moves)

    # 5. Skills calculation
    white_skills = compute_player_skills(
        annotated_moves, "white", white_phase_metrics, accuracies["white"]["accuracy"]
    )
    black_skills = compute_player_skills(
        annotated_moves, "black", black_phase_metrics, accuracies["black"]["accuracy"]
    )

    # 6. Critical moments
    critical_moments = identify_critical_moments(annotated_moves)

    # 7. Perspective setup
    effective_side = (perspective_side or game_dict.get("owner_side") or "white").lower()
    if effective_side not in ("white", "black"):
        effective_side = "white"

    player_name = game_dict.get("white" if effective_side == "white" else "black", "Player")
    opponent_name = game_dict.get("black" if effective_side == "white" else "white", "Opponent")

    total_analyzed = (accuracies["white"]["moves_analyzed"] or 0) + (accuracies["black"]["moves_analyzed"] or 0)
    is_analyzed = total_analyzed > 0 or any(
        m.get("classification") is not None or m.get("eval_cp") is not None or m.get("eval_mate") is not None
        for m in annotated_moves
    )

    return {
        "game_info": {
            "id": game_dict.get("id"),
            "title": game_dict.get("title", "Untitled Game"),
            "event": game_dict.get("event", "Casual Analysis"),
            "site": game_dict.get("site", "ChessLab"),
            "game_date": game_dict.get("game_date", "????.??.??"),
            "round": game_dict.get("round", "-"),
            "white": game_dict.get("white", "White"),
            "black": game_dict.get("black", "Black"),
            "result": game_dict.get("result", "*"),
            "eco_code": game_dict.get("eco_code"),
            "opening_name": game_dict.get("opening_name"),
            "opening_variation": game_dict.get("opening_variation"),
            "total_plies": len(annotated_moves),
            "total_moves": (len(annotated_moves) + 1) // 2,
            "is_analyzed": is_analyzed,
            "total_moves_analyzed": total_analyzed,
            "perspective_side": effective_side,
            "player_name": player_name,
            "opponent_name": opponent_name,
        },
        "performance": {
            "white": {
                "accuracy": accuracies["white"]["accuracy"],
                "acpl": accuracies["white"]["acpl"],
                "moves_analyzed": accuracies["white"]["moves_analyzed"],
                "classifications": white_classes,
                "phase_metrics": white_phase_metrics,
                "skills": white_skills,
            },
            "black": {
                "accuracy": accuracies["black"]["accuracy"],
                "acpl": accuracies["black"]["acpl"],
                "moves_analyzed": accuracies["black"]["moves_analyzed"],
                "classifications": black_classes,
                "phase_metrics": black_phase_metrics,
                "skills": black_skills,
            },
            "overall_phase_metrics": overall_phase_metrics,
        },
        "critical_moments": critical_moments,
    }
