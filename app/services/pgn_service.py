"""
PGN / FEN Service
=================

Handles importing PGN text into a normalized structure (headers + move
list), and exporting a stored game back into standard PGN notation.
Also validates and normalizes raw FEN strings.
"""

from __future__ import annotations

import io

import chess
import chess.pgn


class PgnParseError(ValueError):
    pass


class FenParseError(ValueError):
    pass


def parse_pgn(pgn_text: str) -> dict:
    """
    Parse a single PGN game (the first game found in the text) into a dict
    with headers and an ordered list of moves (SAN + UCI + resulting FEN).
    """
    pgn_io = io.StringIO(pgn_text)
    game = chess.pgn.read_game(pgn_io)
    if game is None:
        raise PgnParseError("No valid PGN game could be parsed from the supplied text.")

    headers = dict(game.headers)
    board = game.board()
    moves = []

    for node in game.mainline():
        move = node.move
        try:
            san = board.san(move)
        except (ValueError, AssertionError) as exc:
            raise PgnParseError(f"Illegal move encountered while parsing PGN: {move}") from exc
        is_white = (board.turn == chess.WHITE)
        ply_number = 2 * (board.fullmove_number - 1) + (1 if is_white else 2)
        fen_before = board.fen()
        board.push(move)
        fen_after = board.fen()
        moves.append({
            "ply_number": ply_number,
            "side": "white" if is_white else "black",
            "move_san": san,
            "move_uci": move.uci(),
            "fen_before": fen_before,
            "fen_after": fen_after,
        })

    return {
        "headers": {
            "Event": headers.get("Event", "Casual Analysis"),
            "Site": headers.get("Site", "Chess Analysis App"),
            "Date": headers.get("Date", "????.??.??"),
            "Round": headers.get("Round", "-"),
            "White": headers.get("White", "White"),
            "Black": headers.get("Black", "Black"),
            "Result": headers.get("Result", "*"),
        },
        "initial_fen": game.headers.get("FEN", chess.STARTING_FEN),
        "moves": moves,
        "final_fen": board.fen(),
    }


def validate_fen(fen: str) -> str:
    """Validate a FEN string and return its normalized (canonical) form."""
    try:
        board = chess.Board(fen)
    except ValueError as exc:
        raise FenParseError(f"Invalid FEN string: {exc}") from exc
    return board.fen()


def moves_to_pgn(headers: dict, uci_moves: list[str], initial_fen: str | None = None) -> str:
    """Build a standard PGN document from stored headers and a UCI move list."""
    game = chess.pgn.Game()
    for key, value in headers.items():
        game.headers[key] = str(value) if value is not None else "*"

    board = chess.Board(initial_fen) if initial_fen else chess.Board()
    if initial_fen and initial_fen != chess.STARTING_FEN:
        game.headers["FEN"] = initial_fen
        game.headers["SetUp"] = "1"

    node = game
    for uci in uci_moves:
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            raise PgnParseError(f"Illegal move '{uci}' cannot be exported to PGN.")
        node = node.add_variation(move)
        board.push(move)

    exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=False)
    return game.accept(exporter)
