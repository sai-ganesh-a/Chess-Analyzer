"""
Opening Service
================

Detects the opening name, ECO code and variation for a game by matching
the position reached against a bundled ECO reference database
(app/static/data/eco.json). Matching is done on the "board fingerprint"
(piece placement + side to move + castling rights), ignoring the halfmove
clock and fullmove number, so transpositions are still recognized.

For a full production deployment this bundled subset can be swapped for a
complete ECO database (e.g. the public-domain "eco.pgn" corpus) without any
changes to the calling code.
"""

from __future__ import annotations

import json
from pathlib import Path

import chess

_ECO_PATH = Path(__file__).resolve().parent.parent / "static" / "data" / "eco.json"


def _fingerprint(fen: str) -> str:
    """Reduce a FEN to board + turn + castling rights, dropping move counters."""
    parts = fen.split(" ")
    return " ".join(parts[:3]) if len(parts) >= 3 else fen


def _load_database() -> dict[str, dict]:
    with open(_ECO_PATH, "r", encoding="utf-8") as fh:
        entries = json.load(fh)
    return {_fingerprint(entry["fen"]): entry for entry in entries}


_ECO_BY_FINGERPRINT = _load_database()


def identify_opening_from_fen(fen: str) -> dict | None:
    """Look up a single position directly against the ECO database."""
    entry = _ECO_BY_FINGERPRINT.get(_fingerprint(fen))
    if entry is None:
        return None
    return {"eco": entry["eco"], "name": entry["name"], "variation": entry["variation"]}


def identify_opening_from_moves(uci_moves: list[str]) -> dict:
    """
    Replay a sequence of UCI moves from the starting position and return the
    deepest (most specific) opening match found along the way. If no move in
    the sequence matches a known entry, a generic result is returned.
    """
    board = chess.Board()
    best_match = identify_opening_from_fen(board.fen()) or {
        "eco": None, "name": "Unknown Opening", "variation": None,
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
