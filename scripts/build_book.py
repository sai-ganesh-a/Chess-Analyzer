"""One-time offline builder for app/static/data/opening_book.json.

Source: lichess-org/chess-openings (a.tsv - e.tsv), licensed under CC0-1.0
(Creative Commons Zero v1.0 Universal - public domain).

Converts the PGN sequences into a compact JSON mapping 4-field EPD
(piece placement, side to move, castling rights, en passant square)
to {"eco": ..., "name": ..., "ply": ...} so transpositions are matched
without any runtime downloads.
"""

from __future__ import annotations

import csv
import io
import json
import sys
import urllib.request
from pathlib import Path

import chess
import chess.pgn

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = PROJECT_ROOT / "app" / "static" / "data" / "opening_book.json"
BASE_URL = "https://raw.githubusercontent.com/lichess-org/chess-openings/master"
FILES = ("a.tsv", "b.tsv", "c.tsv", "d.tsv", "e.tsv")


def _epd_from_board(board: chess.Board) -> str:
    return " ".join(board.fen().split(" ")[:4])


def build_book() -> dict[str, dict]:
    book: dict[str, dict] = {}

    for fname in FILES:
        url = f"{BASE_URL}/{fname}"
        print(f"Fetching {url} ...")
        with urllib.request.urlopen(url, timeout=30) as resp:
            text = resp.read().decode("utf-8")

        reader = csv.DictReader(io.StringIO(text), delimiter="\t")
        for row in reader:
            eco = (row.get("eco") or "").strip()
            name = (row.get("name") or "").strip()
            pgn_moves = (row.get("pgn") or "").strip()
            if not eco or not name or not pgn_moves:
                continue

            game = chess.pgn.read_game(io.StringIO(pgn_moves))
            if game is None:
                continue

            board = game.board()
            line_moves = list(game.mainline_moves())
            total_plies = len(line_moves)
            for ply, move in enumerate(line_moves, start=1):
                board.push(move)
                epd = _epd_from_board(board)
                is_terminal = (ply == total_plies)
                candidate = {
                    "eco": eco,
                    "name": name,
                    "is_terminal": is_terminal,
                    "total_plies": total_plies,
                }
                existing = book.get(epd)
                if existing is None:
                    book[epd] = candidate
                else:
                    # Prefer exact terminal matches over intermediate prefixes,
                    # then shorter total_plies (earliest defining line), then earlier ECO code.
                    cand_rank = (0 if is_terminal else 1, total_plies, eco)
                    exist_rank = (0 if existing["is_terminal"] else 1, existing["total_plies"], existing["eco"])
                    if cand_rank < exist_rank:
                        book[epd] = candidate

    # Compact format: drop ply helper field from final JSON to minimize size
    compact = {
        epd: {"eco": meta["eco"], "name": meta["name"]}
        for epd, meta in book.items()
    }
    return compact


def main() -> int:
    book = build_book()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(
        json.dumps(book, separators=(",", ":"), ensure_ascii=False),
        encoding="utf-8",
    )
    size_kb = OUT_PATH.stat().st_size / 1024.0
    print(f"Wrote {len(book)} EPD positions to {OUT_PATH} ({size_kb:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
