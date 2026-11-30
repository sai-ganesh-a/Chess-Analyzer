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
    parsed_lines: list[tuple[str, str, list[str]]] = []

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
            epds: list[str] = []
            for move in game.mainline_moves():
                board.push(move)
                epds.append(_epd_from_board(board))
            if epds:
                parsed_lines.append((eco, name, epds))

    # Pass 1: Index exact terminal positions (ply == len(epds)).
    # When multiple rows end at the same EPD, keep the earliest ECO / shortest name.
    terminal_book: dict[str, tuple[int, str, str]] = {}
    for eco, name, epds in parsed_lines:
        term_epd = epds[-1]
        total_plies = len(epds)
        cand = (total_plies, eco, name)
        existing = terminal_book.get(term_epd)
        if existing is None or (cand[1], cand[0], cand[2]) < (existing[1], existing[0], existing[2]):
            terminal_book[term_epd] = cand

    # Pass 2: For intermediate positions that have no exact terminal entry,
    # inherit the deepest *already-reached* terminal opening along the line
    # (never a future variation whose distinguishing moves haven't been played).
    prefix_book: dict[str, tuple[int, str, str]] = {}
    for eco, name, epds in parsed_lines:
        last_term: tuple[int, str, str] | None = None
        for ply, epd in enumerate(epds, start=1):
            if epd in terminal_book:
                last_term = terminal_book[epd]
                continue
            if last_term is not None:
                cand = last_term
            else:
                base_name = name.split(": ", 1)[0].strip()
                cand = (0, eco, base_name)
            existing = prefix_book.get(epd)
            # Prefer deeper already-reached terminal ply, then earlier ECO
            if existing is None or (-cand[0], cand[1]) < (-existing[0], existing[1]):
                prefix_book[epd] = cand

    compact: dict[str, dict] = {}
    for epd, (_, eco, name) in prefix_book.items():
        compact[epd] = {"eco": eco, "name": name}
    for epd, (_, eco, name) in terminal_book.items():
        compact[epd] = {"eco": eco, "name": name}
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
