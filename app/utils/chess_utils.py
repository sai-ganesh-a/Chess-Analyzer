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


def is_white_move_from_move(move: dict) -> bool:
    """
    Determine whether a move was played by White using explicit side/color or
    fen_before's active color, falling back to ply_number parity only when
    board state is unavailable.
    """
    side = move.get("side") or move.get("color")
    if isinstance(side, str):
        s = side.strip().lower()
        if s in ("w", "white"):
            return True
        if s in ("b", "black"):
            return False

    fen_before = move.get("fen_before")
    if isinstance(fen_before, str) and fen_before.strip():
        parts = fen_before.strip().split()
        if len(parts) >= 2:
            turn = parts[1].lower()
            if turn == "w":
                return True
            if turn == "b":
                return False

    ply = move.get("ply_number", 1)
    if isinstance(ply, int) and not isinstance(ply, bool):
        return ply % 2 == 1
    return True


def ply_and_move_number_from_fen(fen: str | None) -> tuple[int, int, bool]:
    """
    Return (ply_number, fullmove_number, is_white) for the move to be played
    from `fen`. Standard startpos -> (1, 1, True); move 12 Black -> (24, 12, False).
    """
    if isinstance(fen, str) and fen.strip():
        parts = fen.strip().split()
        if len(parts) >= 2:
            is_white = parts[1].lower() != "b"
            try:
                fullmove = max(1, int(parts[5])) if len(parts) >= 6 else 1
            except ValueError:
                fullmove = 1
            ply = 2 * (fullmove - 1) + (1 if is_white else 2)
            return ply, fullmove, is_white
    return 1, 1, True
