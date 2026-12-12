"""Compare/calibration report generator for PGN files (single or multi-game).

Runs the app's existing sequential Stockfish analysis pipeline and outputs:
  - Per-move CSV files (`ply, side, move (SAN), best (SAN), eval_before, eval_after, win%_loss, my_class`)
    with optional `--chesscom` empty columns (`chesscom_class, note`)
  - Per-game accuracy & ACPL summary
  - One-page classification distribution summary per game and overall
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
from collections import Counter
from pathlib import Path

import chess
import chess.pgn

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import create_app
from app.services.accuracy_service import (
    calculate_game_accuracies,
    normalize_eval_for_ply,
    win_percent,
)
from app.services.analysis_service import analyze_game_sequential
from app.services.engine_service import engine_service
from app.services.pgn_service import parse_pgn
from app.utils.chess_utils import is_white_move_from_move
from app.utils.eval_utils import format_eval as format_eval_util

DISPLAY_LABELS = [
    ("Brilliant", "Brilliant"),
    ("Great Move", "Great"),
    ("Best", "Best"),
    ("Excellent", "Excellent"),
    ("Good", "Good"),
    ("Book Move", "Book"),
    ("Inaccuracy", "Inaccuracy"),
    ("Mistake", "Mistake"),
    ("Miss", "Miss"),
    ("Blunder", "Blunder"),
    ("Forced Move", "Forced"),
]


def _split_pgn_games(pgn_path: Path) -> list[tuple[str, str]]:
    """Return list of (label, pgn_text) for every game inside a PGN file."""
    text = pgn_path.read_text(encoding="utf-8", errors="replace")
    buf = io.StringIO(text)
    games: list[tuple[str, str]] = []
    idx = 0
    while True:
        game = chess.pgn.read_game(buf)
        if game is None:
            break
        idx += 1
        exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=False)
        single_pgn = game.accept(exporter)
        white = game.headers.get("White", "White")
        black = game.headers.get("Black", "Black")
        games.append((f"{pgn_path.stem}_g{idx:02d}_{white}_vs_{black}", single_pgn))
    return games


def analyze_single_pgn_game(pgn_text: str) -> dict:
    parsed = parse_pgn(pgn_text)
    moves_input = parsed["moves"]
    results = analyze_game_sequential(moves_input)

    acc_input = [
        {
            "ply_number": r["ply_number"],
            "side": r.get("side"),
            "fen_before": r["fen_before"],
            "fen_after": r["fen_after"],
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
    counts = Counter()
    for r in results:
        is_white = is_white_move_from_move(r)
        cp_b, mate_b = normalize_eval_for_ply(r["eval_cp_before"], r["eval_mate_before"], is_white)
        cp_a, mate_a = normalize_eval_for_ply(r["eval_cp_after"], r["eval_mate_after"], is_white)
        w_before = win_percent(cp_b, mate_b)
        w_after = win_percent(cp_a, mate_a)
        win_loss = round(max(0.0, w_before - w_after), 2)
        cls = r["classification"]
        counts[cls] += 1

        rows.append({
            "ply": r["ply_number"],
            "side": "White" if is_white else "Black",
            "move (SAN)": r["move_san"],
            "best (SAN)": r["best_move_san"] or "-",
            "eval_before": format_eval_util(r["eval_cp_before"], r["eval_mate_before"], r["fen_before"]),
            "eval_after": format_eval_util(r["eval_cp_after"], r["eval_mate_after"], r["fen_after"]),
            "win%_loss": f"{win_loss:.2f}",
            "my_class": cls,
        })

    return {
        "headers": parsed.get("headers", {}),
        "rows": rows,
        "white": game_acc["white"],
        "black": game_acc["black"],
        "counts": counts,
    }


def write_csv(data: dict, out_path: Path, chesscom_cols: bool) -> None:
    fieldnames = [
        "ply", "side", "move (SAN)", "best (SAN)",
        "eval_before", "eval_after", "win%_loss", "my_class",
    ]
    if chesscom_cols:
        fieldnames.extend(["chesscom_class", "note"])

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in data["rows"]:
            out_row = dict(row)
            if chesscom_cols:
                out_row["chesscom_class"] = ""
                out_row["note"] = ""
            writer.writerow(out_row)


def _safe_filename(name: str) -> str:
    return "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in name)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate per-move CSVs and calibration summary from PGN(s).")
    parser.add_argument("target", type=Path, help="PGN file or directory containing PGN files.")
    parser.add_argument("--out-dir", type=Path, default=Path("tests/compare"), help="Output CSV directory.")
    parser.add_argument("--chesscom", action="store_true", help="Include empty chesscom_class and note columns.")
    parser.add_argument("--quiet-rows", action="store_true", help="Only print per-game summaries and distribution table.")
    parser.add_argument("--skip-existing", action="store_true", help="Reuse existing CSVs in --out-dir instead of re-running Stockfish.")
    args = parser.parse_args()

    if args.target.is_dir():
        pgn_files = sorted(args.target.glob("*.pgn"))
    else:
        pgn_files = [args.target]

    if not pgn_files:
        print(f"No PGN files found at {args.target}")
        return 1

    all_games: list[tuple[str, str]] = []
    for p in pgn_files:
        all_games.extend(_split_pgn_games(p))

    app = create_app("development")
    overall_counts: Counter = Counter()
    per_game_summaries: list[tuple[str, dict]] = []

    try:
        with app.app_context():
            for idx, (label, single_pgn) in enumerate(all_games, start=1):
                csv_name = _safe_filename(label) + ".csv"
                csv_path = args.out_dir / csv_name
                if args.skip_existing and csv_path.is_file():
                    counts: Counter = Counter()
                    with open(csv_path, "r", encoding="utf-8", newline="") as fh:
                        for row in csv.DictReader(fh):
                            counts[row["my_class"]] += 1
                    data = {"counts": counts, "rows": [], "white": {}, "black": {}}
                    overall_counts.update(counts)
                    per_game_summaries.append((label, data))
                    print(f"[{idx}/{len(all_games)}] {label} -> reused {csv_path} ({sum(counts.values())} plies)")
                    continue

                data = analyze_single_pgn_game(single_pgn)
                write_csv(data, csv_path, chesscom_cols=args.chesscom)

                overall_counts.update(data["counts"])
                per_game_summaries.append((label, data))

                w = data["white"]
                b = data["black"]
                print(
                    f"[{idx}/{len(all_games)}] {label} -> {csv_path} | "
                    f"W: acc={w['accuracy']}%, ACPL={w['acpl']} ({w['moves_analyzed']} moves) | "
                    f"B: acc={b['accuracy']}%, ACPL={b['acpl']} ({b['moves_analyzed']} moves)"
                )
                if not args.quiet_rows:
                    for row in data["rows"]:
                        print(
                            f"  {row['ply']:>3} | {row['side']:<5} | {row['move (SAN)']:<8} | "
                            f"{row['best (SAN)']:<8} | {row['eval_before']:>7} | {row['eval_after']:>7} | "
                            f"{row['win%_loss']:>6}% | {row['my_class']}"
                        )
    finally:
        engine_service.shutdown()

    # One-page distribution summary
    print("\n=== DISTRIBUTION SUMMARY ===")
    header = "Game".ljust(36) + " | " + " | ".join(f"{short:>4}" for _, short in DISPLAY_LABELS) + " | Total"
    print(header)
    print("-" * len(header))
    for label, data in per_game_summaries:
        c = data["counts"]
        total = sum(c.values())
        short_name = label[:36]
        vals = " | ".join(f"{c.get(k, 0):>4}" for k, _ in DISPLAY_LABELS)
        print(f"{short_name:<36} | {vals} | {total:>5}")

    print("-" * len(header))
    total_all = sum(overall_counts.values())
    vals_all = " | ".join(f"{overall_counts.get(k, 0):>4}" for k, _ in DISPLAY_LABELS)
    print(f"{'OVERALL':<36} | {vals_all} | {total_all:>5}")
    if total_all > 0:
        pcts = " | ".join(f"{100.0 * overall_counts.get(k, 0) / total_all:3.0f}%" for k, _ in DISPLAY_LABELS)
        print(f"{'SHARE %':<36} | {pcts} |")

    # Flag unusual patterns
    print("\n=== OBSERVATIONS ===")
    if total_all > 0:
        if overall_counts.get("Great Move", 0) == 0:
            print(f"- Unusual: 0 Great Moves across {len(per_game_summaries)} games ({total_all} plies).")
        if overall_counts.get("Brilliant", 0) == 0:
            print(f"- Note: 0 Brilliant moves across {len(per_game_summaries)} games ({total_all} plies).")
        book_pct = 100.0 * overall_counts.get("Book Move", 0) / total_all
        if book_pct > 40.0:
            print(f"- Unusual: Book Move share is {book_pct:.1f}% (> 40%).")
        miss_cnt = overall_counts.get("Miss", 0)
        if miss_cnt == 0:
            print(f"- Note: 0 Miss moves across {len(per_game_summaries)} games.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
