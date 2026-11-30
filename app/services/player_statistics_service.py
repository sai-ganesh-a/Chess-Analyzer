"""
Player Statistics Service
=========================

Aggregates analyzed games for a specific user to generate long-term metrics
for the Player Accuracy Dashboard:
- Global metric cards (Total games, Avg accuracy, Blunders, Mistakes, Inaccuracies, Best accuracy)
- Accuracy trends over time with date-range filters
- Performance breakdown by game phase with sample sizes
- Move classification distribution (filterable by White/Black/All)
- White vs. Black performance comparisons
- Deterministic, evidence-based improvement insights
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.extensions import db
from app.models import Game, Move, User
from app.services.accuracy_service import (
    calculate_game_accuracies,
    calculate_move_accuracy,
    calculate_centipawn_loss,
    normalize_eval_for_ply,
)
from app.services.game_performance_service import assign_move_phases
from app.utils.chess_utils import is_white_move_from_move


def _parse_game_datetime(game: Game) -> datetime:
    """Best-effort extraction of game datetime from game_date string or created_at."""
    if game.game_date and game.game_date != "????.??.??":
        for fmt in ("%Y.%m.%d", "%Y-%m-%d", "%Y/%m/%d"):
            try:
                dt = datetime.strptime(game.game_date[:10], fmt)
                return dt.replace(tzinfo=timezone.utc)
            except ValueError:
                pass
    if game.created_at:
        if game.created_at.tzinfo is None:
            return game.created_at.replace(tzinfo=timezone.utc)
        return game.created_at
    return datetime.now(timezone.utc)


def filter_user_games(
    games: list[Game],
    user: User | None = None,
    date_range: str = "all",
    color: str = "all",
    result: str = "all",
    opening: str | None = None,
) -> list[Game]:
    """Apply client-side/in-memory filters to a list of loaded games."""
    now = datetime.now(timezone.utc)
    filtered = []

    for game in games:
        # Date range filter
        game_dt = _parse_game_datetime(game)
        if date_range == "7d" and game_dt < now - timedelta(days=7):
            continue
        elif date_range == "30d" and game_dt < now - timedelta(days=30):
            continue
        elif date_range == "90d" and game_dt < now - timedelta(days=90):
            continue

        # Color filter
        owner_side = (game.owner_side or "").lower()
        if not owner_side and user:
            chesscom_lower = (user.chess_com_username or "").strip().lower()
            u_lower = (user.username or "").strip().lower()
            w_lower = (game.white or "").strip().lower()
            b_lower = (game.black or "").strip().lower()
            if (chesscom_lower and chesscom_lower in w_lower) or (u_lower and u_lower in w_lower):
                owner_side = "white"
            elif (chesscom_lower and chesscom_lower in b_lower) or (u_lower and u_lower in b_lower):
                owner_side = "black"

        if color in ("white", "black") and owner_side != color:
            continue

        # Result filter
        if result in ("win", "loss", "draw"):
            game_result = (game.result or "*").strip()
            if result == "draw":
                if game_result not in ("1/2-1/2", "0.5-0.5", "1/2"):
                    continue
            elif result == "win":
                if owner_side == "white" and game_result in ("1-0", "1 - 0"):
                    pass
                elif owner_side == "black" and game_result in ("0-1", "0 - 1"):
                    pass
                else:
                    continue
            elif result == "loss":
                if owner_side == "white" and game_result in ("0-1", "0 - 1"):
                    pass
                elif owner_side == "black" and game_result in ("1-0", "1 - 0"):
                    pass
                else:
                    continue

        # Opening filter
        if opening and opening.strip():
            op_term = opening.strip().lower()
            eco = (game.eco_code or "").lower()
            op_name = (game.opening_name or "").lower()
            if op_term not in eco and op_term not in op_name:
                continue

        filtered.append(game)

    return filtered


def compute_player_dashboard_data(
    user_id: int,
    date_range: str = "all",
    color: str = "all",
    result: str = "all",
    opening: str | None = None,
) -> dict[str, Any]:
    """
    Generate all analytics needed for the Player Accuracy Dashboard.
    Scattered across eligible saved games of the authenticated user.
    """
    user = db.session.get(User, user_id)

    # Query all games belonging to the user
    user_games = (
        Game.query.filter_by(user_id=user_id)
        .order_by(Game.created_at.asc())
        .all()
    )

    # Filter games
    eligible_games = filter_user_games(
        user_games,
        user=user,
        date_range=date_range,
        color=color,
        result=result,
        opening=opening,
    )

    total_blunders = 0
    total_mistakes = 0
    total_inaccuracies = 0

    classifications_white: dict[str, int] = {
        "Brilliant": 0, "Great Move": 0, "Best": 0, "Excellent": 0, "Good": 0,
        "Book Move": 0, "Inaccuracy": 0, "Mistake": 0, "Blunder": 0, "Miss": 0, "Forced Move": 0,
    }
    classifications_black: dict[str, int] = dict(classifications_white)

    phase_stats: dict[str, dict[str, Any]] = {
        "opening": {"accuracies": [], "moves": 0},
        "middlegame": {"accuracies": [], "moves": 0},
        "endgame": {"accuracies": [], "moves": 0},
    }

    white_accuracies: list[float] = []
    black_accuracies: list[float] = []
    all_game_accuracies: list[float] = []

    trends: list[dict[str, Any]] = []
    all_recent_games: list[dict[str, Any]] = []

    for game in eligible_games:
        raw_moves = game.moves.order_by(Move.ply_number).all()
        total_moves_count = len(raw_moves)
        classified_moves_count = sum(1 for m in raw_moves if m.classification)

        owner_side = (game.owner_side or "").lower()
        if not owner_side and user:
            chesscom_lower = (user.chess_com_username or "").strip().lower()
            u_lower = (user.username or "").strip().lower()
            w_lower = (game.white or "").strip().lower()
            b_lower = (game.black or "").strip().lower()
            if (chesscom_lower and chesscom_lower in w_lower) or (u_lower and u_lower in w_lower):
                owner_side = "white"
            elif (chesscom_lower and chesscom_lower in b_lower) or (u_lower and u_lower in b_lower):
                owner_side = "black"
        if owner_side not in ("white", "black"):
            owner_side = "white"

        player_side = owner_side
        opponent = game.black if player_side == "white" else game.white
        game_dt = _parse_game_datetime(game)
        formatted_date = game_dt.strftime("%Y-%m-%d")

        # Determine analysis status
        if total_moves_count == 0:
            status_label = "Empty Game"
            status_badge = "bg-secondary"
        elif classified_moves_count == total_moves_count:
            status_label = "Fully Analyzed"
            status_badge = "bg-success"
        elif classified_moves_count > 0:
            status_label = f"Analyzed ({classified_moves_count}/{total_moves_count})"
            status_badge = "bg-info"
        else:
            status_label = "Saved (Unanalyzed)"
            status_badge = "bg-secondary text-light"

        player_acc = None
        game_blunders = 0
        game_mistakes = 0
        game_inaccuracies = 0

        # If at least some moves are classified, compute accuracy and stats
        if classified_moves_count > 0:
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
                for m in raw_moves
            ]

            annotated_moves = assign_move_phases(move_dicts)
            game_acc = calculate_game_accuracies(annotated_moves)
            player_acc = game_acc[player_side]["accuracy"]

            if player_side == "white" and player_acc is not None:
                white_accuracies.append(player_acc)
            elif player_side == "black" and player_acc is not None:
                black_accuracies.append(player_acc)

            if player_acc is not None:
                all_game_accuracies.append(player_acc)

            prev_eval_cp = 0
            prev_eval_mate = None

            for m in annotated_moves:
                ply = m.get("ply_number", 1)
                cls = m.get("classification")
                is_white = is_white_move_from_move(m)
                is_player_move = is_white if player_side == "white" else (not is_white)

                norm_cls = "Miss" if cls.lower() in ("miss", "missed win") else cls
                if is_white and norm_cls in classifications_white:
                    classifications_white[norm_cls] += 1
                elif not is_white and norm_cls in classifications_black:
                    classifications_black[norm_cls] += 1

                if is_player_move:
                    if cls == "Blunder":
                        total_blunders += 1
                        game_blunders += 1
                    elif cls == "Mistake":
                        total_mistakes += 1
                        game_mistakes += 1
                    elif cls == "Inaccuracy":
                        total_inaccuracies += 1
                        game_inaccuracies += 1

                    # Phase tracking for player
                    phase = m.get("phase", "middlegame")
                    cp_after = m.get("eval_cp")
                    mate_after = m.get("eval_mate")
                    cp_before = m.get("eval_cp_before", prev_eval_cp)
                    mate_before = m.get("eval_mate_before", prev_eval_mate)

                    norm_cp_before, norm_mate_before = normalize_eval_for_ply(cp_before, mate_before, is_white)
                    norm_cp_after, norm_mate_after = normalize_eval_for_ply(cp_after, mate_after, is_white)

                    acc = calculate_move_accuracy(
                        norm_cp_before, norm_mate_before, norm_cp_after, norm_mate_after, classification=cls
                    )
                    if acc is not None:
                        phase_stats[phase]["accuracies"].append(acc)
                        phase_stats[phase]["moves"] += 1

                prev_eval_cp = m.get("eval_cp")
                prev_eval_mate = m.get("eval_mate")

            # Add to chronological trend chart if accuracy is computed
            trends.append({
                "game_id": game.id,
                "title": game.title or f"{game.white} vs {game.black}",
                "date": formatted_date,
                "opponent": opponent,
                "player_side": player_side,
                "result": game.result,
                "accuracy": player_acc,
                "blunders": game_blunders,
                "mistakes": game_mistakes,
                "inaccuracies": game_inaccuracies,
                "opening": game.opening_name or game.eco_code or "Unknown",
            })

        # Add to all recent games list (both analyzed and unanalyzed)
        all_recent_games.append({
            "game_id": game.id,
            "title": game.title or f"{game.white} vs {game.black}",
            "white": game.white,
            "black": game.black,
            "opponent": opponent,
            "player_side": player_side,
            "result": game.result,
            "opening": game.opening_name or game.eco_code or "Unknown",
            "date": formatted_date,
            "game_url": game.game_url,
            "time_control": game.time_control,
            "accuracy": player_acc,
            "blunders": game_blunders,
            "mistakes": game_mistakes,
            "inaccuracies": game_inaccuracies,
            "moves_count": (total_moves_count + 1) // 2,
            "total_plies": total_moves_count,
            "analyzed_plies": classified_moves_count,
            "status": status_label,
            "status_badge": status_badge,
            "can_view_report": classified_moves_count > 0,
            "can_continue_analysis": classified_moves_count < total_moves_count,
        })

    # Global metric calculations
    total_analyzed = len(trends)
    total_saved = len(eligible_games)
    avg_accuracy = round(sum(all_game_accuracies) / len(all_game_accuracies), 1) if all_game_accuracies else None
    best_accuracy = max(all_game_accuracies) if all_game_accuracies else None

    # Phase aggregated accuracy
    phase_breakdown = {}
    for phase_name in ("opening", "middlegame", "endgame"):
        acc_list = phase_stats[phase_name]["accuracies"]
        moves_count = phase_stats[phase_name]["moves"]
        phase_breakdown[phase_name] = {
            "accuracy": round(sum(acc_list) / len(acc_list), 1) if acc_list else None,
            "moves_analyzed": moves_count,
        }

    # Combined classification counts
    combined_classifications = {}
    for key in classifications_white:
        if color == "white":
            combined_classifications[key] = classifications_white[key]
        elif color == "black":
            combined_classifications[key] = classifications_black[key]
        else:
            combined_classifications[key] = classifications_white[key] + classifications_black[key]

    # White vs Black comparison
    avg_white_acc = round(sum(white_accuracies) / len(white_accuracies), 1) if white_accuracies else None
    avg_black_acc = round(sum(black_accuracies) / len(black_accuracies), 1) if black_accuracies else None

    # Deterministic Insights
    insights = _generate_improvement_insights(
        total_analyzed=total_analyzed,
        avg_accuracy=avg_accuracy,
        avg_white_acc=avg_white_acc,
        avg_black_acc=avg_black_acc,
        white_games_count=len(white_accuracies),
        black_games_count=len(black_accuracies),
        phase_breakdown=phase_breakdown,
        total_blunders=total_blunders,
        total_mistakes=total_mistakes,
        trends=trends,
    )

    # Sort recent games descending (newest first)
    recent_games_list = list(reversed(all_recent_games))

    return {
        "summary": {
            "total_saved_games": total_saved,
            "total_analyzed_games": total_analyzed,
            "average_accuracy": avg_accuracy,
            "best_accuracy": best_accuracy,
            "total_blunders": total_blunders,
            "total_mistakes": total_mistakes,
            "total_inaccuracies": total_inaccuracies,
        },
        "trends": trends,
        "phase_breakdown": phase_breakdown,
        "classifications": combined_classifications,
        "color_comparison": {
            "white": {"accuracy": avg_white_acc, "games": len(white_accuracies)},
            "black": {"accuracy": avg_black_acc, "games": len(black_accuracies)},
        },
        "insights": insights,
        "recent_games": recent_games_list,
    }


def _generate_improvement_insights(
    total_analyzed: int,
    avg_accuracy: float | None,
    avg_white_acc: float | None,
    avg_black_acc: float | None,
    white_games_count: int,
    black_games_count: int,
    phase_breakdown: dict[str, Any],
    total_blunders: int,
    total_mistakes: int,
    trends: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """
    Produce deterministic, grounded coaching insights based only on
    verified empirical patterns across the user's analyzed games.
    """
    insights = []

    if total_analyzed < 1:
        return [
            {
                "type": "info",
                "title": "Analyze Games to Unlock Insights",
                "description": "Run Stockfish Game Review on your saved games to unlock personalized accuracy trends and empirical performance patterns.",
            }
        ]

    # 1. Overall Accuracy Level Insight
    if avg_accuracy is not None:
        if avg_accuracy >= 80.0:
            insights.append({
                "type": "strength",
                "title": "High Overall Accuracy",
                "description": f"Across {total_analyzed} analyzed game(s), your average accuracy is {avg_accuracy}%, demonstrating disciplined opening play and reliable conversion of advantages.",
            })
        elif avg_accuracy >= 65.0:
            insights.append({
                "type": "pattern",
                "title": "Solid Competitive Play",
                "description": f"Across {total_analyzed} analyzed game(s), your average accuracy is {avg_accuracy}%. You consistently find strong plans; minimizing unforced tactical mistakes will lift your performance above 80%.",
            })
        else:
            insights.append({
                "type": "warning",
                "title": "Tactical Calculation Priority",
                "description": f"Across {total_analyzed} analyzed game(s), your average accuracy is {avg_accuracy}%. Games are largely determined by tactical swings; double-checking opponent candidate responses will yield rapid gains.",
            })

    # 2. Color disparity / balance insight
    if avg_white_acc is not None and avg_black_acc is not None and white_games_count >= 1 and black_games_count >= 1:
        diff = round(avg_white_acc - avg_black_acc, 1)
        if diff >= 4.0:
            insights.append({
                "type": "pattern",
                "title": "Stronger as White",
                "description": f"You average {avg_white_acc}% accuracy as White compared to {avg_black_acc}% as Black (+{diff}% difference). Focus on opening preparation and active counterplay with the black pieces.",
            })
        elif diff <= -4.0:
            insights.append({
                "type": "pattern",
                "title": "Stronger as Black",
                "description": f"You average {avg_black_acc}% accuracy as Black compared to {avg_white_acc}% as White (+{abs(diff)}% difference). Consider refining your first-move initiative as White.",
            })
        else:
            insights.append({
                "type": "strength",
                "title": "Balanced Play as Both Colors",
                "description": f"Your performance as White ({avg_white_acc}%) and Black ({avg_black_acc}%) is exceptionally balanced ({abs(diff)}% variance), showing reliable preparation regardless of piece color.",
            })

    # 3. Phase disparity insight
    op_acc = phase_breakdown.get("opening", {}).get("accuracy")
    mid_acc = phase_breakdown.get("middlegame", {}).get("accuracy")
    end_acc = phase_breakdown.get("endgame", {}).get("accuracy")

    valid_phases = []
    if op_acc and phase_breakdown["opening"]["moves_analyzed"] >= 5:
        valid_phases.append(("Opening", op_acc))
    if mid_acc and phase_breakdown["middlegame"]["moves_analyzed"] >= 5:
        valid_phases.append(("Middlegame", mid_acc))
    if end_acc and phase_breakdown["endgame"]["moves_analyzed"] >= 5:
        valid_phases.append(("Endgame", end_acc))

    if len(valid_phases) >= 2:
        best_p = max(valid_phases, key=lambda x: x[1])
        worst_p = min(valid_phases, key=lambda x: x[1])
        if best_p[1] - worst_p[1] >= 4.0:
            insights.append({
                "type": "phase",
                "title": f"{worst_p[0]} Focus Area",
                "description": f"Your {worst_p[0]} accuracy ({worst_p[1]}%) lags behind your {best_p[0]} ({best_p[1]}%). Spending extra study time on {worst_p[0]} strategy will directly improve your results.",
            })
        else:
            insights.append({
                "type": "strength",
                "title": "Consistent Phase Execution",
                "description": f"Your accuracy across phases is well-rounded, led by {best_p[0]} play at {best_p[1]}%.",
            })

    # 4. Tactical Blunder Rate
    if total_analyzed >= 1:
        blunders_per_game = round(total_blunders / total_analyzed, 1)
        if blunders_per_game <= 0.8:
            insights.append({
                "type": "strength",
                "title": "Low Blunder Frequency",
                "description": f"You average only {blunders_per_game} blunder(s) per game ({total_blunders} total). Your tactical caution and king safety awareness are strong assets.",
            })
        elif blunders_per_game >= 2.0:
            insights.append({
                "type": "warning",
                "title": "Blunder Reduction Priority",
                "description": f"You average {blunders_per_game} blunders per game ({total_blunders} total). Taking an extra 5 seconds before every move to verify checks, captures, and threats will significantly boost your results.",
            })
        else:
            insights.append({
                "type": "pattern",
                "title": "Moderate Tactical Stability",
                "description": f"You average {blunders_per_game} blunder(s) and {round(total_mistakes / total_analyzed, 1)} mistake(s) per game. Focusing on tactical calculation in complex middlegame positions will tighten your games.",
            })

    # 5. Accuracy momentum across recent games
    if len(trends) >= 4:
        recent_accs = [t["accuracy"] for t in trends[-3:] if t.get("accuracy") is not None]
        earlier_accs = [t["accuracy"] for t in trends[:3] if t.get("accuracy") is not None]
        if len(recent_accs) >= 2 and len(earlier_accs) >= 2:
            recent_avg = sum(recent_accs) / len(recent_accs)
            earlier_avg = sum(earlier_accs) / len(earlier_accs)
            diff = round(recent_avg - earlier_avg, 1)
            if diff >= 3.0:
                insights.append({
                    "type": "trend_positive",
                    "title": "Upward Accuracy Momentum",
                    "description": f"Your accuracy over recent games has increased by +{diff}% compared to earlier games ({round(recent_avg, 1)}% vs {round(earlier_avg, 1)}%). Keep up the disciplined play!",
                })

    return insights
