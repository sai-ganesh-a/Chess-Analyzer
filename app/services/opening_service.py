"""
Opening Service
================

Detects the opening name, ECO code, variation, and book membership for a game
by matching the position reached against the bundled local opening book
(app/static/data/opening_book.json, built offline from Lichess chess-openings
under CC0-1.0), with fallback to eco.json.

Matching is done by 4-field EPD (piece placement + side to move + castling
rights + en passant square), dropping halfmove clock and fullmove number, so
transpositions are recognized without any runtime downloads.
"""

from __future__ import annotations

import json
from pathlib import Path

import chess

_DATA_DIR = Path(__file__).resolve().parent.parent / "static" / "data"
_BOOK_PATH = _DATA_DIR / "opening_book.json"
_ECO_PATH = _DATA_DIR / "eco.json"


def _epd(fen: str | None) -> str:
    """Reduce a FEN to 4-field EPD (pieces, turn, castling, en passant)."""
    if not fen or not isinstance(fen, str):
        return ""
    parts = fen.strip().split()
    return " ".join(parts[:4]) if len(parts) >= 4 else fen.strip()


def _split_opening_name(full_name: str, variation: str | None = None) -> tuple[str, str | None]:
    if variation:
        return full_name, variation
    if ": " in full_name:
        base, var = full_name.split(": ", 1)
        return base.strip(), var.strip() or None
    return full_name, None


def _load_database() -> dict[str, dict]:
    if _BOOK_PATH.is_file():
        with open(_BOOK_PATH, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        db: dict[str, dict] = {}
        for epd_key, entry in raw.items():
            name, variation = _split_opening_name(entry.get("name", ""), entry.get("variation"))
            db[_epd(epd_key)] = {
                "eco": entry.get("eco"),
                "name": name,
                "variation": variation,
            }
        return db

    with open(_ECO_PATH, "r", encoding="utf-8") as fh:
        entries = json.load(fh)
    db = {}
    for entry in entries:
        name, variation = _split_opening_name(entry.get("name", ""), entry.get("variation") or None)
        db[_epd(entry["fen"])] = {
            "eco": entry.get("eco"),
            "name": name,
            "variation": variation,
        }
    return db


_BOOK_BY_EPD = _load_database()


def is_book_position(fen_after: str | None) -> bool:
    """Return True if the position reached after a move is in the opening book (EPD match)."""
    key = _epd(fen_after)
    if not key:
        return False
    return key in _BOOK_BY_EPD


def identify_opening_from_fen(fen: str) -> dict | None:
    """Look up a single position directly against the opening book by EPD."""
    entry = _BOOK_BY_EPD.get(_epd(fen))
    if entry is None:
        return None
    return {
        "eco": entry["eco"],
        "name": entry["name"],
        "variation": entry["variation"],
    }


identify_opening = identify_opening_from_fen


def identify_opening_from_moves(uci_moves: list[str]) -> dict:
    """
    Replay a sequence of UCI moves from the starting position and return the
    deepest (most specific) opening match found along the way. If no move in
    the sequence matches a known entry, a generic result is returned.
    """
    board = chess.Board()
    best_match = identify_opening_from_fen(board.fen()) or {
        "eco": None,
        "name": "Unknown Opening",
        "variation": None,
    }

    for uci in uci_moves:
        try:
            move = chess.Move.from_uci(uci)
            if move not in board.legal_moves:
                break
            board.push(move)
        except (ValueError, AssertionError):
            break

        match = identify_opening_from_fen(board.fen())
        if match is not None:
            best_match = match

    return best_match
