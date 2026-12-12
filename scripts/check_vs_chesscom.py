"""Check ChessLab move classifications against Chess.com ground-truth labels.

Loads the filled ground-truth CSV (`tests/compare/review_rows_6_games.csv` if it
contains filled `chesscom_class` entries, falling back to
`tests/compare/review_rows_6_games_all_filled.csv`), runs the analysis pipeline
on `tests/data/mygames/reviewed_6_games.pgn`, and prints:
- Exact agreement count (`X / N` labeled moves)
- Full ChessLab-vs-Chess.com confusion matrix

Usage:
    python scripts/check_vs_chesscom.py
"""

from __future__ import annotations

import csv
import io
import sys
from collections import Counter, defaultdict
from pathlib import Path

import chess.pgn

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import create_app
from app.services.analysis_service import analyze_game_sequential
from app.services.engine_service import engine_service
from app.services.pgn_service import parse_pgn

DEFAULT_PGN = PROJECT_ROOT / "tests" / "data" / "mygames" / "reviewed_6_games.pgn"
PRIMARY_CSV = PROJECT_ROOT / "tests" / "compare" / "review_rows_6_games.csv"
FALLBACK_CSV = PROJECT_ROOT / "tests" / "compare" / "review_rows_6_games_all_filled.csv"


def _load_ground_truth() -> tuple[Path, dict[tuple[str, int], str]]:
    """Return (csv_path, {(game_key, ply): chesscom_class}) for non-empty rows."""
    candidates = [PRIMARY_CSV, FALLBACK_CSV]
    for path in candidates:
        if not path.is_file():
            continue
        truth: dict[tuple[str, int], str] = {}
        with open(path, "r", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                cc = (row.get("chesscom_class") or "").strip()
                if not cc:
                    continue
                game_key = (row.get("game") or "").strip()
                ply = int(row["ply"])
                truth[(game_key, ply)] = cc
        if truth:
            return path, truth
    raise FileNotFoundError("No filled ground-truth CSV found in tests/compare/.")


def _split_pgn_games(pgn_path: Path) -> list[tuple[str, str]]:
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
        games.append((f"g{idx:02d}_{white}_vs_{black}", single_pgn))
    return games


def print_report(truth_path: Path, truth: dict[tuple[str, int], str], predicted: dict[tuple[str, int], str]) -> int:
    total = len(truth)
    matches = 0
    matrix: dict[str, Counter] = defaultdict(Counter)
    all_cc_labels: set[str] = set()
    all_cl_labels: set[str] = set()

    for key, cc_label in sorted(truth.items()):
        cl_label = predicted.get(key, "MISSING")
        if cl_label == cc_label:
            matches += 1
        matrix[cl_label][cc_label] += 1
        all_cl_labels.add(cl_label)
        all_cc_labels.add(cc_label)

    pct = (100.0 * matches / total) if total else 0.0
    print(f"Ground-truth CSV: {truth_path}")
    print(f"Exact agreement: {matches} / {total} ({pct:.1f}%)\n")

    cc_cols = sorted(all_cc_labels)
    cl_rows = sorted(all_cl_labels)

    print("=== CONFUSION MATRIX (rows = ChessLab, cols = Chess.com) ===")
    header = f"{'ChessLab \\ Chess.com':<20} | " + " | ".join(f"{c:>10}" for c in cc_cols) + " | Total"
    print(header)
    print("-" * len(header))
    for cl in cl_rows:
        row_total = sum(matrix[cl].values())
        vals = " | ".join(f"{matrix[cl].get(cc, 0):>10}" for cc in cc_cols)
        print(f"{cl:<20} | {vals} | {row_total:>5}")
    print("-" * len(header))
    col_totals = " | ".join(f"{sum(matrix[cl].get(cc, 0) for cl in cl_rows):>10}" for cc in cc_cols)
    print(f"{'Total':<20} | {col_totals} | {total:>5}")
    return 0


def main() -> int:
    truth_path, truth = _load_ground_truth()
    app = create_app()
    predicted: dict[tuple[str, int], str] = {}
    with app.app_context():
        try:
            for game_key, single_pgn in _split_pgn_games(DEFAULT_PGN):
                parsed = parse_pgn(single_pgn)
                results = analyze_game_sequential(parsed["moves"])
                for r in results:
                    predicted[(game_key, int(r["ply_number"]))] = r["classification"]
        finally:
            engine_service.shutdown()

    return print_report(truth_path, truth, predicted)


if __name__ == "__main__":
    raise SystemExit(main())
