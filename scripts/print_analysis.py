"""Baseline analysis printer for a PGN file or FEN + move list.

Uses the app's existing analysis pipeline and Stockfish settings without
modifying any engine or classification behavior.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import chess

# Ensure project root is importable when invoked as `python scripts/print_analysis.py`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import create_app
from app.services.accuracy_service import (
    calculate_centipawn_loss,
    calculate_game_accuracies,
    calculate_move_accuracy,
    normalize_eval_for_ply,
    win_percent,
)
from app.services.analysis_service import analyze_game_sequential
from app.services.engine_service import engine_service
from app.services.opening_service import _epd, identify_opening_from_fen
from app.services.pgn_service import parse_pgn
from app.utils.chess_utils import is_white_move_from_move


def _format_eval(eval_cp: int | None, eval_mate: int | None) -> str:
    if eval_mate is not None:
        return f"#{eval_mate}"
    if eval_cp is None:
        return "None"
    return f"{eval_cp:+d}" if eval_cp != 0 else "0"


def _build_moves_from_fen(fen: str, raw_moves: list[str]) -> list[dict]:
    board = chess.Board(fen)
    moves: list[dict] = []
    for token in raw_moves:
        try:
            move = chess.Move.from_uci(token)
            if move not in board.legal_moves:
                move = board.parse_san(token)
        except ValueError:
            move = board.parse_san(token)
        is_white = (board.turn == chess.WHITE)
        ply_num = 2 * (board.fullmove_number - 1) + (1 if is_white else 2)
        san = board.san(move)
        fen_before = board.fen()
        board.push(move)
        fen_after = board.fen()
        moves.append({
            "ply_number": ply_num,
            "side": "white" if is_white else "black",
            "move_san": san,
            "move_uci": move.uci(),
            "fen_before": fen_before,
            "fen_after": fen_after,
        })
    return moves


def run_analysis(moves_input: list[dict]) -> dict:
    results = analyze_game_sequential(moves_input)

    acc_input = [
        {
            "ply_number": r["ply_number"],
            "side": r.get("side"),
            "fen_before": r["fen_before"],
            "eval_cp": r["eval_cp_after"],
            "eval_mate": r["eval_mate_after"],
            "eval_cp_before": r["eval_cp_before"],
            "eval_mate_before": r["eval_mate_before"],
            "classification": r["classification"],
        }
        for r in results
    ]
    game_acc = calculate_game_accuracies(acc_input)

    rows = []
    for r in results:
        ply = r["ply_number"]
        is_white = is_white_move_from_move(r)
        side = "White" if is_white else "Black"

        cp_b, mate_b = normalize_eval_for_ply(r["eval_cp_before"], r["eval_mate_before"], is_white)
        cp_a, mate_a = normalize_eval_for_ply(r["eval_cp_after"], r["eval_mate_after"], is_white)

        loss_cp = calculate_centipawn_loss(cp_b, mate_b, cp_a, mate_a)
        w_before = win_percent(cp_b, mate_b)
        w_after = win_percent(cp_a, mate_a)
        delta_win = max(0.0, w_before - w_after)
        move_acc = calculate_move_accuracy(
            cp_b, mate_b, cp_a, mate_a, classification=r["classification"]
        )

        opening_str = "-"
        opening_epd = None
        if r["classification"] == "Book Move":
            opening_epd = _epd(r["fen_after"])
            op = identify_opening_from_fen(r["fen_after"])
            if op:
                op_label = f"{op.get('eco') or ''} {op.get('name') or ''}".strip()
                if op.get("variation"):
                    op_label = f"{op_label}: {op['variation']}"
                opening_str = f"{op_label} [EPD: {opening_epd}]"
            else:
                opening_str = f"[EPD: {opening_epd}]"

        rows.append({
            "ply": ply,
            "side": side,
            "played_san": r["move_san"],
            "best_san": r["best_move_san"] or "-",
            "eval_before": _format_eval(r["eval_cp_before"], r["eval_mate_before"]),
            "eval_after": _format_eval(r["eval_cp_after"], r["eval_mate_after"]),
            "eval_cp_before": r["eval_cp_before"],
            "eval_mate_before": r["eval_mate_before"],
            "eval_cp_after": r["eval_cp_after"],
            "eval_mate_after": r["eval_mate_after"],
            "loss_cp": loss_cp,
            "delta_win_pct": round(delta_win, 2),
            "classification": r["classification"],
            "accuracy_of_move": move_acc,
            "opening": opening_str,
            "opening_epd": opening_epd,
        })

    return {
        "rows": rows,
        "white": game_acc["white"],
        "black": game_acc["black"],
    }


def format_report(data: dict) -> str:
    header = (
        f"{'ply':>3} | {'side':<5} | {'played (SAN)':<12} | {'best (SAN)':<10} | "
        f"{'eval_before':>11} | {'eval_after':>10} | {'loss_cp':>7} | "
        f"{'delta_win%':>10} | {'classification':<14} | {'accuracy_of_move':>16} | {'opening'}"
    )
    sep = "-" * len(header)
    lines = [header, sep]
    for row in data["rows"]:
        acc_str = f"{row['accuracy_of_move']:.1f}%" if row["accuracy_of_move"] is not None else "None"
        loss_str = str(row["loss_cp"]) if row["loss_cp"] is not None else "None"
        opening_str = row.get("opening", "-")
        lines.append(
            f"{row['ply']:>3} | {row['side']:<5} | {row['played_san']:<12} | {row['best_san']:<10} | "
            f"{row['eval_before']:>11} | {row['eval_after']:>10} | {loss_str:>7} | "
            f"{row['delta_win_pct']:>9.2f}% | {row['classification']:<14} | {acc_str:>16} | {opening_str}"
        )

    w = data["white"]
    b = data["black"]
    lines.append(sep)
    lines.append(
        f"White: accuracy={w['accuracy']}%, ACPL={w['acpl']}, moves_analyzed={w['moves_analyzed']}"
    )
    lines.append(
        f"Black: accuracy={b['accuracy']}%, ACPL={b['acpl']}, moves_analyzed={b['moves_analyzed']}"
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run baseline game analysis and print table.")
    parser.add_argument("--pgn", type=Path, help="Path to a PGN file.")
    parser.add_argument("--fen", type=str, help="Starting FEN string.")
    parser.add_argument("--moves", nargs="*", default=[], help="Moves (SAN or UCI) from --fen.")
    parser.add_argument("--json-out", type=Path, help="Optional path to save JSON output.")
    parser.add_argument("--txt-out", type=Path, help="Optional path to save text table output.")
    args = parser.parse_args()

    if args.pgn:
        pgn_text = args.pgn.read_text(encoding="utf-8")
        parsed = parse_pgn(pgn_text)
        moves_input = parsed["moves"]
    elif args.fen:
        moves_input = _build_moves_from_fen(args.fen, args.moves)
    else:
        parser.error("Provide either --pgn or --fen with --moves.")
        return 2

    app = create_app("development")
    try:
        with app.app_context():
            data = run_analysis(moves_input)
    finally:
        engine_service.shutdown()

    text_output = format_report(data)
    print(text_output)

    if args.txt_out:
        args.txt_out.parent.mkdir(parents=True, exist_ok=True)
        args.txt_out.write_text(text_output + "\n", encoding="utf-8")
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
