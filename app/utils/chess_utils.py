"""Chess-domain utility functions built on top of python-chess."""

from __future__ import annotations

import chess


def legal_moves_for_square(fen: str, square_name: str) -> list[str]:
    """Return a list of legal destination squares (UCI) for a piece on square_name."""
    board = chess.Board(fen)
    try:
        square = chess.parse_square(square_name)
    except ValueError:
        return []
    return [
        move.uci() for move in board.legal_moves if move.from_square == square
    ]


def all_legal_moves(fen: str) -> list[dict]:
    """Return every legal move in the position as UCI + SAN pairs."""
    board = chess.Board(fen)
    result = []
    for move in board.legal_moves:
        result.append({"uci": move.uci(), "san": board.san(move)})
    return result


def san_list_to_uci(fen: str, san_moves: list[str]) -> list[str]:
    """Convert a sequence of SAN moves, played in order from fen, into UCI."""
    board = chess.Board(fen)
    uci_moves = []
    for san in san_moves:
        move = board.parse_san(san)
        uci_moves.append(move.uci())
        board.push(move)
    return uci_moves


def board_to_piece_map(fen: str) -> dict:
    """Return a dict of {square_name: 'wP'/'bK'/...} for rendering a board."""
    board = chess.Board(fen)
    mapping = {}
    for square, piece in board.piece_map().items():
        color_prefix = "w" if piece.color == chess.WHITE else "b"
        mapping[chess.square_name(square)] = f"{color_prefix}{piece.symbol().upper()}"
    return mapping


def is_valid_fen(fen: str) -> bool:
    try:
        chess.Board(fen)
        return True
    except ValueError:
        return False
