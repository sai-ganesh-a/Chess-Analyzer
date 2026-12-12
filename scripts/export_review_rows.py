"""Export all non-routine moves (Brilliant, Great Move, Mistake, Miss, Blunder)
across the 6-game benchmark CSVs into one consolidated review CSV.

Usage:
    python scripts/export_review_rows.py
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config.classification_config import MATE_LOSS_FLOOR, MATE_WIN_CAP
from app.services.accuracy_service import win_percent

TARGET_CLASSES = {"Brilliant", "Great Move", "Mistake", "Miss", "Blunder"}
COMPARE_DIR = PROJECT_ROOT / "tests" / "compare"
OUT_CSV = COMPARE_DIR / "review_rows_6_games.csv"

FIELDNAMES = [
    "game",
    "ply",
    "side",
    "move SAN",
    "class",
    "eval_before",
    "eval_after",
    "win_before_mover",
    "delta_w",
    "prev_opponent_delta_w",
    "best SAN",
    "chesscom_class",
]


def _win_from_eval_str(eval_str: str, side: str) -> float:
    """Convert a formatted White-POV eval string ('+0.54', '-1.20', '#3', '-#2') to mover win%."""
    s = (eval_str or "").strip()
    is_white = side.strip().lower() == "white"
    if s.startswith("#"):
        return MATE_WIN_CAP if is_white else MATE_LOSS_FLOOR
    if s.startswith("-#"):
        return MATE_LOSS_FLOOR if is_white else MATE_WIN_CAP
    if s == "1-0":
        return 100.0 if is_white else 0.0
    if s == "0-1":
        return 0.0 if is_white else 100.0
    try:
        pawns = float(s)
    except ValueError:
        return 50.0
    cp = int(round(pawns * 100.0))
    mover_cp = cp if is_white else -cp
    return win_percent(mover_cp, None)


def main() -> int:
    csv_files = sorted(COMPARE_DIR.glob("reviewed_6_games_g*.csv"))
    if not csv_files:
        print(f"No reviewed_6_games_g*.csv files found in {COMPARE_DIR}", file=sys.stderr)
        return 1

    exported_rows: list[dict[str, str]] = []
    for path in csv_files:
        game_label = path.stem.replace("reviewed_6_games_", "", 1)
        prev_delta_w = "0.00"
        with open(path, "r", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                cls = (row.get("my_class") or "").strip()
                delta_w = (row.get("win%_loss") or "0.00").strip()
                if cls in TARGET_CLASSES:
                    win_before = _win_from_eval_str(row.get("eval_before", ""), row.get("side", "White"))
                    exported_rows.append({
                        "game": game_label,
                        "ply": row.get("ply", ""),
                        "side": row.get("side", ""),
                        "move SAN": row.get("move (SAN)", ""),
                        "class": cls,
                        "eval_before": row.get("eval_before", ""),
                        "eval_after": row.get("eval_after", ""),
                        "win_before_mover": f"{win_before:.2f}",
                        "delta_w": delta_w,
                        "prev_opponent_delta_w": prev_delta_w,
                        "best SAN": row.get("best (SAN)", ""),
                        "chesscom_class": "",
                    })
                prev_delta_w = delta_w

    with open(OUT_CSV, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(exported_rows)

    print(f"Exported {len(exported_rows)} rows to {OUT_CSV}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
