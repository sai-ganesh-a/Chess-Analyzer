"""
Analysis Service
================

Turns raw Stockfish output into higher-level, human-friendly insights:
move classification (Best, Blunder, Brilliant, ...), material counts,
and game-state flags (check, checkmate, stalemate, repetition, 50-move rule).
"""

from __future__ import annotations

import logging
from typing import Any

import chess

from app.config import classification_config as cls_cfg
from app.services.accuracy_service import win_percent
from app.services.engine_service import EngineLine, engine_service
from app.services.opening_service import is_book_position
from config import Config

logger = logging.getLogger(__name__)

# Win-probability loss (Delta-W in percentage points) thresholds for move classification
WIN_PROB_CLASSIFICATION_THRESHOLDS = [
    ("Excellent", cls_cfg.EXCELLENT_MAX_WIN_LOSS),
    ("Good", cls_cfg.GOOD_MAX_WIN_LOSS),
    ("Inaccuracy", cls_cfg.INACCURACY_MAX_WIN_LOSS),
    ("Mistake", cls_cfg.MISTAKE_MAX_WIN_LOSS),
    ("Blunder", cls_cfg.BLUNDER_MAX_WIN_LOSS),
]

# Centipawn loss thresholds preserved for backward compatibility
CLASSIFICATION_THRESHOLDS = [
    ("Best", 0),
    ("Excellent", 20),
    ("Good", 60),
    ("Inaccuracy", 120),
    ("Mistake", 250),
    ("Blunder", 10_000),
]

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}

# Standard piece values in centipawns for precise sacrifice and material balance tracking
PIECE_VALUES_CP = {
    chess.PAWN: 100,
    chess.KNIGHT: 300,
    chess.BISHOP: 325,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}


def _material_balance_cp(board: chess.Board, mover_is_white: bool) -> int:
    """Calculate material balance in centipawns from the mover's perspective."""
    mover_color = chess.WHITE if mover_is_white else chess.BLACK
    opp_color = chess.BLACK if mover_is_white else chess.WHITE
    total = 0
    for piece_type, cp_val in PIECE_VALUES_CP.items():
        if cp_val:
            total += (len(board.pieces(piece_type, mover_color)) - len(board.pieces(piece_type, opp_color))) * cp_val
    return total


def _evaluate_gate_a1(
    board_before: chess.Board,
    played_uci: str,
    m1_line: EngineLine,
    m2_line: EngineLine,
    m3_line: EngineLine | None,
    mover_is_white: bool,
    cp_after: int,
    mate_after: int | None,
) -> bool:
    """
    Gate A1: Persistent Positional Sacrifice evaluation.
    Requires:
    1. Objective soundness: Win%(T1) >= 50.0% (or CP(T1) >= 0 cp, or mover forced mate).
    2. MultiPV Uniqueness: Delta-W(1,2) >= 15.0% AND (Delta-CP(1,2) >= 150 cp when not mate & |CP1| <= 600).
    3. Alternative Consistency: Delta-W(1,3) >= 15.0% when M3 is present.
    4. Persistent Deficit: Net material deficit at T2 <= -100 cp AND persists at T4 <= -100 cp along PV.
    5. Non-terminal: No checkmate delivered on or before T4 (tactical mates belong to Gate A2).
    """
    # 1. Objective soundness
    w_after = win_percent(cp_after, mate_after)
    if not (w_after >= 50.0 or cp_after >= 0 or (mate_after is not None and mate_after > 0)):
        return False

    # 2. Alternative Candidate Superiority (MultiPV-3)
    cp_1 = _signed_cp_for_side(m1_line.eval_cp, m1_line.eval_mate, mover_is_white)
    mate_1 = m1_line.eval_mate if mover_is_white else (-m1_line.eval_mate if m1_line.eval_mate is not None else None)
    w_1 = win_percent(cp_1, mate_1)

    cp_2 = _signed_cp_for_side(m2_line.eval_cp, m2_line.eval_mate, mover_is_white)
    mate_2 = m2_line.eval_mate if mover_is_white else (-m2_line.eval_mate if m2_line.eval_mate is not None else None)
    w_2 = win_percent(cp_2, mate_2)

    delta_w_12 = w_1 - w_2
    if delta_w_12 < 15.0:
        return False

    # Primary centipawn gap (applicable when neither candidate is mate and eval within reasonable bound)
    if m1_line.eval_mate is None and m2_line.eval_mate is None:
        delta_cp_12 = cp_1 - cp_2
        if abs(cp_1) <= 600 and delta_cp_12 < 150:
            return False

    # 3. Alternative Consistency Guard (M3)
    if m3_line is not None:
        cp_3 = _signed_cp_for_side(m3_line.eval_cp, m3_line.eval_mate, mover_is_white)
        mate_3 = m3_line.eval_mate if mover_is_white else (-m3_line.eval_mate if m3_line.eval_mate is not None else None)
        w_3 = win_percent(cp_3, mate_3)
        if (w_1 - w_3) < 15.0:
            return False

    # 4. Material trajectory along PV: deficit must be persistent
    pv = list(m1_line.pv_uci) if m1_line.pv_uci else []
    if not pv:
        pv = [played_uci]
    elif pv[0] != played_uci:
        pv = [played_uci] + pv

    # Persistent sacrifice requires at least 4 plies of PV evidence
    if len(pv) < 4:
        return False

    bal_0 = _material_balance_cp(board_before, mover_is_white)
    try:
        # Step T1: mover plays played_uci
        m_t1 = chess.Move.from_uci(pv[0])
        if m_t1 not in board_before.legal_moves:
            return False
        b_t1 = board_before.copy()
        b_t1.push(m_t1)
        if b_t1.is_checkmate():
            return False

        # Step T2: opponent's response along PV
        m_t2 = chess.Move.from_uci(pv[1])
        if m_t2 not in b_t1.legal_moves:
            return False
        b_t2 = b_t1.copy()
        b_t2.push(m_t2)
        if b_t2.is_checkmate():
            return False

        bal_2 = _material_balance_cp(b_t2, mover_is_white)
        delta_m2 = bal_2 - bal_0
        if delta_m2 > -100:
            return False

        # Step T3: mover follow-up along PV
        m_t3 = chess.Move.from_uci(pv[2])
        if m_t3 not in b_t2.legal_moves:
            return False
        b_t3 = b_t2.copy()
        b_t3.push(m_t3)
        if b_t3.is_checkmate():
            return False

        # Step T4: opponent response along PV
        m_t4 = chess.Move.from_uci(pv[3])
        if m_t4 not in b_t3.legal_moves:
            return False
        b_t4 = b_t3.copy()
        b_t4.push(m_t4)
        if b_t4.is_checkmate():
            return False

        bal_4 = _material_balance_cp(b_t4, mover_is_white)
        delta_m4 = bal_4 - bal_0

        # Persistent deficit: must still be down at least 100 cp at T4
        return delta_m4 <= -100
    except Exception as exc:
        logger.debug("Gate A1 evaluation error: %s", exc)
        return False


def _evaluate_gate_a2(
    board_before: chess.Board,
    played_uci: str,
    m1_line: EngineLine,
    m2_line: EngineLine,
    m3_line: EngineLine | None,
    mover_is_white: bool,
    cp_after: int,
    mate_after: int | None,
) -> bool:
    """
    Gate A2: Tactical Combination evaluation.
    Requires:
    1. Absolute post-move win probability >= 80.0% (or mover forced mate).
    2. MultiPV Uniqueness: Delta-W(1,2) >= 20.0% AND Delta-CP(1,2) >= 200 cp.
    3. Sacrifice & Recovery: Net sacrifice at T2 <= -100 cp AND recovery by T4 (delta_m4 >= 0) OR checkmate.
    """
    # Condition 1: Absolute Post-Move Win Probability >= 80.0% (or mover forced mate)
    w_after = win_percent(cp_after, mate_after)
    if not (w_after >= 80.0 or (mate_after is not None and mate_after > 0)):
        return False

    # Condition 2: Alternative Candidate Superiority (MultiPV-3)
    cp_1 = _signed_cp_for_side(m1_line.eval_cp, m1_line.eval_mate, mover_is_white)
    mate_1 = m1_line.eval_mate if mover_is_white else (-m1_line.eval_mate if m1_line.eval_mate is not None else None)
    w_1 = win_percent(cp_1, mate_1)

    cp_2 = _signed_cp_for_side(m2_line.eval_cp, m2_line.eval_mate, mover_is_white)
    mate_2 = m2_line.eval_mate if mover_is_white else (-m2_line.eval_mate if m2_line.eval_mate is not None else None)
    w_2 = win_percent(cp_2, mate_2)

    delta_w_12 = w_1 - w_2
    delta_cp_12 = cp_1 - cp_2

    if delta_w_12 < 20.0 or delta_cp_12 < 200:
        return False

    # Condition 3: Tactical Sacrifice and Recovery Verification along PV
    pv = list(m1_line.pv_uci) if m1_line.pv_uci else []
    if not pv:
        pv = [played_uci]
    elif pv[0] != played_uci:
        pv = [played_uci] + pv

    bal_0 = _material_balance_cp(board_before, mover_is_white)
    try:
        # Step T1: mover plays played_uci
        m_t1 = chess.Move.from_uci(pv[0])
        if m_t1 not in board_before.legal_moves:
            return False
        b_t1 = board_before.copy()
        b_t1.push(m_t1)
        if b_t1.is_checkmate():
            return False

        if len(pv) < 2:
            return False

        # Step T2: opponent's top response along PV
        m_t2 = chess.Move.from_uci(pv[1])
        if m_t2 not in b_t1.legal_moves:
            return False
        b_t2 = b_t1.copy()
        b_t2.push(m_t2)

        bal_2 = _material_balance_cp(b_t2, mover_is_white)
        delta_m2 = bal_2 - bal_0

        # Sacrifice requirement: net material deficit at T2 <= -100 cp (at least 1 pawn)
        if delta_m2 > -100:
            return False

        # Recovery requirement: by T4 material recovered (delta_m4 >= 0) OR forced checkmate
        has_forced_mate = (mate_after is not None and mate_after > 0) or (mate_1 is not None and mate_1 > 0)
        if has_forced_mate or b_t2.is_checkmate():
            return True

        if len(pv) >= 4:
            m_t3 = chess.Move.from_uci(pv[2])
            if m_t3 not in b_t2.legal_moves:
                return False
            b_t3 = b_t2.copy()
            b_t3.push(m_t3)
            if b_t3.is_checkmate():
                return True

            m_t4 = chess.Move.from_uci(pv[3])
            if m_t4 not in b_t3.legal_moves:
                return False
            b_t4 = b_t3.copy()
            b_t4.push(m_t4)

            bal_4 = _material_balance_cp(b_t4, mover_is_white)
            delta_m4 = bal_4 - bal_0

            return delta_m4 >= 0 or b_t4.is_checkmate()
        elif len(pv) == 3:
            m_t3 = chess.Move.from_uci(pv[2])
            if m_t3 in b_t2.legal_moves:
                b_t3 = b_t2.copy()
                b_t3.push(m_t3)
                if b_t3.is_checkmate():
                    return True
            return False
        else:
            return False
    except Exception as exc:
        logger.debug("Gate A2 evaluation error: %s", exc)
        return False


def _outcome_class(win_pct: float) -> str:
    """Map mover win% into losing / equal / winning outcome classes."""
    if win_pct < cls_cfg.OUTCOME_LOSING_WIN_MAX:
        return "losing"
    if win_pct <= cls_cfg.OUTCOME_EQUAL_WIN_MAX:
        return "equal"
    return "winning"


def _is_trivial_recapture(board_before: chess.Board | None, played_uci: str) -> bool:
    """
    Return True if the played move is a straightforward recapture onto the square
    where the opponent just captured on the immediately preceding ply.
    """
    if board_before is None or not board_before.move_stack:
        return False
    try:
        played_move = chess.Move.from_uci(played_uci)
    except ValueError:
        return False
    if not board_before.is_capture(played_move):
        return False

    prev_move = board_before.move_stack[-1]
    if prev_move.to_square != played_move.to_square:
        return False

    attacker = board_before.piece_at(played_move.from_square)
    target = board_before.piece_at(played_move.to_square)
    if attacker is None or target is None:
        return False
    attacker_val = PIECE_VALUES_CP.get(attacker.piece_type, 0)
    target_val = PIECE_VALUES_CP.get(target.piece_type, 0)
    return target_val >= PIECE_VALUES_CP[chess.KNIGHT] or attacker_val <= target_val


def _has_hanging_or_underdefended_sacrifice(
    board_after_move: chess.Board,
    moved_to_sq: int,
    mover_color: bool,
) -> bool:
    """
    Static exchange check on the position immediately after the played move:
    returns True if the moved piece (or another non-king piece of the mover)
    can be captured for free (undefended) or by a strictly lower-value piece.
    """
    opp_color = not mover_color
    candidate_squares = [moved_to_sq] + [
        sq
        for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT)
        for sq in board_after_move.pieces(pt, mover_color)
        if sq != moved_to_sq
    ]

    for sq in candidate_squares:
        victim = board_after_move.piece_at(sq)
        if victim is None or victim.color != mover_color or victim.piece_type == chess.KING:
            continue
        attackers = board_after_move.attackers(opp_color, sq)
        if not attackers:
            continue

        victim_val = PIECE_VALUES_CP.get(victim.piece_type, 0)
        is_defended = bool(board_after_move.attackers(mover_color, sq))
        if not is_defended:
            if victim_val >= 100:
                return True
        else:
            min_attacker_val = min(
                PIECE_VALUES_CP.get(board_after_move.piece_at(a_sq).piece_type, 9999)
                for a_sq in attackers
                if board_after_move.piece_at(a_sq) is not None
            )
            if min_attacker_val < victim_val:
                return True

    return False


def _evaluate_brilliant_move(
    cp_before: int,
    cp_after: int,
    mate_before: int | None,
    mate_after: int | None,
    played_uci: str,
    board_before: chess.Board | None,
    multipv_lines: list[EngineLine] | None,
    opp_best_uci: str | None = None,
) -> bool:
    """
    Brilliant = sound move (win% loss <= BRILLIANT_MAX_LOSS) with a real material
    sacrifice (after opponent's best reply, mover material is lower by >= SACRIFICE_MIN_CP
    and moved/nearby piece can be captured for free or by a lower-value piece),
    while not already winning (win% before < 90%) and not losing after (win% after >= 50%).
    """
    if board_before is None:
        return False

    if mate_before is not None and mate_before > 0:
        return False
    w_before = win_percent(cp_before, mate_before)
    if w_before >= cls_cfg.BRILLIANT_MAX_WIN_BEFORE:
        return False

    w_after = win_percent(cp_after, mate_after)
    if w_after < cls_cfg.BRILLIANT_MIN_WIN_AFTER:
        return False

    delta_w = max(0.0, w_before - w_after)
    if delta_w > cls_cfg.BRILLIANT_MAX_LOSS:
        return False

    if _is_trivial_recapture(board_before, played_uci):
        return False

    try:
        played_move = chess.Move.from_uci(played_uci)
    except ValueError:
        return False
    if played_move not in board_before.legal_moves:
        return False

    mover_is_white = board_before.turn == chess.WHITE
    mover_color = board_before.turn
    bal_0 = _material_balance_cp(board_before, mover_is_white)

    b1 = board_before.copy()
    b1.push(played_move)
    if b1.is_checkmate():
        return False

    if not _has_hanging_or_underdefended_sacrifice(b1, played_move.to_square, mover_color):
        return False

    reply_uci = opp_best_uci
    if not reply_uci and multipv_lines:
        m1 = multipv_lines[0]
        if m1.pv_uci and len(m1.pv_uci) >= 2 and m1.pv_uci[0] == played_uci:
            reply_uci = m1.pv_uci[1]

    if not reply_uci:
        return False

    try:
        reply_move = chess.Move.from_uci(reply_uci)
    except ValueError:
        return False
    if reply_move not in b1.legal_moves:
        return False

    b2 = b1.copy()
    b2.push(reply_move)
    bal_2 = _material_balance_cp(b2, mover_is_white)

    return (bal_2 - bal_0) <= -cls_cfg.SACRIFICE_MIN_CP


def _evaluate_great_move(
    cp_before: int,
    cp_after: int,
    mate_before: int | None,
    mate_after: int | None,
    multipv_lines: list[EngineLine] | None,
    board_before: chess.Board | None,
    played_uci: str,
) -> bool:
    """
    GREAT = played move is the engine's top move AND MultiPV >= 2 evidence shows:
    (a) only-move: win%(top move) - win%(second best) >= GREAT_GAP, or
    (b) outcome change: top move improves result class relative to second-best MultiPV line
        (e.g. M2 is losing/equal while M1 is equal/winning).
    Disallowed when MultiPV < 2, win%(before) >= GREAT_MAX_WIN_BEFORE, already mating,
    forced, or trivial recapture.
    """
    if multipv_lines is None or len(multipv_lines) < 2 or board_before is None:
        return False

    if mate_before is not None and mate_before > 0:
        return False

    w_before = win_percent(cp_before, mate_before)
    if w_before < cls_cfg.GREAT_MIN_WIN_BEFORE or w_before >= cls_cfg.GREAT_MAX_WIN_BEFORE:
        return False

    if _is_trivial_recapture(board_before, played_uci):
        return False

    m1_line = multipv_lines[0]
    m2_line = multipv_lines[1]
    if m1_line.best_move_uci != played_uci:
        return False

    mover_is_white = board_before.turn == chess.WHITE
    cp_1 = _signed_cp_for_side(m1_line.eval_cp, m1_line.eval_mate, mover_is_white)
    mate_1 = m1_line.eval_mate if mover_is_white else (-m1_line.eval_mate if m1_line.eval_mate is not None else None)
    w_1 = win_percent(cp_1, mate_1)

    cp_2 = _signed_cp_for_side(m2_line.eval_cp, m2_line.eval_mate, mover_is_white)
    mate_2 = m2_line.eval_mate if mover_is_white else (-m2_line.eval_mate if m2_line.eval_mate is not None else None)
    w_2 = win_percent(cp_2, mate_2)

    # (a) Only-move MultiPV gap
    if (w_1 - w_2) >= cls_cfg.GREAT_GAP:
        return True

    # (b) Outcome class improvement compared against the second-best MultiPV line
    rank = {"losing": 0, "equal": 1, "winning": 2}
    if rank[_outcome_class(w_1)] > rank[_outcome_class(w_2)]:
        return True

    return False


def _is_gate_a1_candidate(
    board_before: chess.Board,
    move_uci: str,
    best_before: EngineLine | None,
    cp_before: int,
    mate_before: int | None,
) -> bool:
    """
    Fast in-memory pre-filter to detect whether an engine-best move is a potential
    Gate A1 persistent positional sacrifice candidate. Avoids expensive MultiPV searches
    for routine non-sacrificial moves and temporary combinations.
    """
    if best_before is None or best_before.best_move_uci != move_uci:
        return False

    # Shared exclusion: Garbage time / crushing runaway advantage
    w_before = win_percent(cp_before, mate_before)
    if w_before >= 98.0 or cp_before >= 700 or (mate_before is not None and 0 < mate_before <= 5):
        return False

    mover_is_white = board_before.turn == chess.WHITE

    # Gate A1 requires post-move soundness >= 50.0% (or mover eval >= 0 cp, or mover forced mate)
    m1_cp = _signed_cp_for_side(best_before.eval_cp, best_before.eval_mate, mover_is_white)
    m1_mate = best_before.eval_mate if mover_is_white else (-best_before.eval_mate if best_before.eval_mate is not None else None)
    w_1 = win_percent(m1_cp, m1_mate)
    if not (w_1 >= 50.0 or m1_cp >= 0 or (m1_mate is not None and m1_mate > 0)):
        return False

    pv = best_before.pv_uci
    if not pv or len(pv) < 4:
        return False

    try:
        pv_seq = list(pv)
        if pv_seq[0] != move_uci:
            pv_seq = [move_uci] + pv_seq

        if len(pv_seq) < 4:
            return False

        # Step T1: mover plays move_uci
        m1 = chess.Move.from_uci(pv_seq[0])
        if m1 not in board_before.legal_moves:
            return False
        b1 = board_before.copy()
        b1.push(m1)
        if b1.is_checkmate():
            return False

        # Step T2: opponent's response along PV
        m2 = chess.Move.from_uci(pv_seq[1])
        if m2 not in b1.legal_moves:
            return False
        b2 = b1.copy()
        b2.push(m2)
        if b2.is_checkmate():
            return False

        bal_0 = _material_balance_cp(board_before, mover_is_white)
        bal_2 = _material_balance_cp(b2, mover_is_white)
        delta_m2 = bal_2 - bal_0

        # Requirement: Net material sacrifice at T2 <= -100 cp (at least 1 pawn)
        if delta_m2 > -100:
            return False

        # Step T3: mover follow-up along PV
        m3 = chess.Move.from_uci(pv_seq[2])
        if m3 not in b2.legal_moves:
            return False
        b3 = b2.copy()
        b3.push(m3)
        if b3.is_checkmate():
            return False

        # Step T4: opponent response along PV
        m4 = chess.Move.from_uci(pv_seq[3])
        if m4 not in b3.legal_moves:
            return False
        b4 = b3.copy()
        b4.push(m4)
        if b4.is_checkmate():
            return False

        bal_4 = _material_balance_cp(b4, mover_is_white)
        delta_m4 = bal_4 - bal_0

        # Requirement: Deficit persists at T4 (delta_m4 <= -100 cp)
        return delta_m4 <= -100
    except Exception:
        return False


def _is_gate_a2_candidate(
    board_before: chess.Board,
    move_uci: str,
    best_before: EngineLine | None,
    cp_before: int,
    mate_before: int | None,
) -> bool:
    """
    Fast in-memory pre-filter to detect whether an engine-best move is a potential
    Gate A2 tactical combination candidate. Avoids expensive MultiPV searches for
    routine non-sacrificial moves and non-recovering pawn trades.

    Requirements:
    1. Played move matches engine's best move.
    2. Shared garbage-time exclusions pass.
    3. Net material sacrifice at T2 is at least 100 cp (delta_m2 <= -100 cp).
    4. Pass 1 PV demonstrates recovery by T4 (delta_m4 >= 0 cp) OR provides
       independently verified forced-mate / checkmate evidence.
    """
    if best_before is None or best_before.best_move_uci != move_uci:
        return False

    # Shared exclusion: Garbage time / crushing runaway advantage
    w_before = win_percent(cp_before, mate_before)
    if w_before >= 98.0 or cp_before >= 700 or (mate_before is not None and 0 < mate_before <= 5):
        return False

    mover_is_white = board_before.turn == chess.WHITE

    # Gate A2 requires decisive post-move win probability >= 80.0% (or mover forced mate)
    m1_cp = _signed_cp_for_side(best_before.eval_cp, best_before.eval_mate, mover_is_white)
    m1_mate = best_before.eval_mate if mover_is_white else (-best_before.eval_mate if best_before.eval_mate is not None else None)
    w_1 = win_percent(m1_cp, m1_mate)
    if not (w_1 >= 80.0 or (m1_mate is not None and m1_mate > 0)):
        return False

    pv = best_before.pv_uci
    if not pv or len(pv) < 2:
        return False

    mover_is_white = board_before.turn == chess.WHITE
    try:
        # Align PV sequence ensuring first ply is move_uci
        pv_seq = list(pv)
        if pv_seq[0] != move_uci:
            pv_seq = [move_uci] + pv_seq

        # Step T1: mover plays move_uci
        m1 = chess.Move.from_uci(pv_seq[0])
        if m1 not in board_before.legal_moves:
            return False
        b1 = board_before.copy()
        b1.push(m1)
        if b1.is_checkmate():
            return False

        if len(pv_seq) < 2:
            return False

        # Step T2: opponent's response along PV
        m2 = chess.Move.from_uci(pv_seq[1])
        if m2 not in b1.legal_moves:
            return False
        b2 = b1.copy()
        b2.push(m2)

        bal_0 = _material_balance_cp(board_before, mover_is_white)
        bal_2 = _material_balance_cp(b2, mover_is_white)
        delta_m2 = bal_2 - bal_0

        # Requirement 3: Net material sacrifice at T2 <= -100 cp (at least 1 pawn)
        if delta_m2 > -100:
            return False

        # Requirement 4: Recovery by T4 OR verified forced mate
        # Handle mate score separately from centipawn score
        mover_mate = best_before.eval_mate if mover_is_white else (-best_before.eval_mate if best_before.eval_mate is not None else None)
        has_forced_mate = (mover_mate is not None and mover_mate > 0) or b2.is_checkmate()
        if has_forced_mate:
            return True

        # Check recovery by T4 along PV
        if len(pv_seq) >= 4:
            m3 = chess.Move.from_uci(pv_seq[2])
            if m3 not in b2.legal_moves:
                return False
            b3 = b2.copy()
            b3.push(m3)
            if b3.is_checkmate():
                return True

            m4 = chess.Move.from_uci(pv_seq[3])
            if m4 not in b3.legal_moves:
                return False
            b4 = b3.copy()
            b4.push(m4)

            bal_4 = _material_balance_cp(b4, mover_is_white)
            delta_m4 = bal_4 - bal_0

            return delta_m4 >= 0 or b4.is_checkmate()
        elif len(pv_seq) == 3:
            m3 = chess.Move.from_uci(pv_seq[2])
            if m3 in b2.legal_moves:
                b3 = b2.copy()
                b3.push(m3)
                if b3.is_checkmate():
                    return True
            return False
        else:
            # Truncated PV without mate evidence: cannot assume recovery
            return False
    except Exception:
        return False


def _signed_cp_for_side(
    eval_cp: int | None,
    eval_mate: int | None,
    white_to_move: bool,
    is_terminal_loss: bool = False,
) -> int:
    """
    Convert an engine evaluation (given from White's POV) into a
    single centipawn-equivalent number from the perspective of the side
    that is about to move, so losses can be compared directly.
    Bounded to +/- 3000 to maintain consistency with AccuracyService and
    avoid artificial hundred-thousand centipawn spikes.
    """
    if is_terminal_loss:
        return -3000

    if eval_mate is not None:
        if eval_mate > 0:
            white_cp = 3000 - min(abs(eval_mate) * 10, 500)
        elif eval_mate < 0:
            white_cp = -(3000 - min(abs(eval_mate) * 10, 500))
        else:
            # eval_mate == 0: checkmate on board
            # If White is to move, White is checkmated (-3000).
            # If Black is to move, Black is checkmated (+3000 for White).
            white_cp = -3000 if white_to_move else 3000
        return white_cp if white_to_move else -white_cp

    cp = eval_cp or 0
    cp = max(-3000, min(3000, cp))
    return cp if white_to_move else -cp


def _classification_win_percent(cp: int | None, mate: int | None) -> float:
    """Map mate and centipawn evaluations onto a unified 0..100 win% scale."""
    if mate is not None:
        return cls_cfg.MATE_WIN_CAP if mate >= 0 else cls_cfg.MATE_LOSS_FLOOR
    return win_percent(cp, None)


def classify_move(
    cp_before: int,
    cp_after: int,
    played_uci: str,
    best_uci: str | None,
    is_only_legal_move: bool,
    ply_number: int,
    mate_before: int | None = None,
    mate_after: int | None = None,
    is_stalemate: bool = False,
    multipv_lines: list[EngineLine] | None = None,
    board_before: chess.Board | None = None,
    fen_after: str | None = None,
    allow_book: bool = True,
    book_max_ply: int | None = None,
    opp_best_uci: str | None = None,
    prev_opp_delta_w: float | None = None,
) -> str:
    """
    Classify a played move by comparing the evaluation before and after it
    was played, both expressed from the mover's own perspective (so a
    positive number is always good for the side that just moved).
    Priority order: Book > Forced > Brilliant > Great > Best > Mate/Miss/Win% > ...
    """
    max_book_ply = book_max_ply if book_max_ply is not None else Config.BOOK_MAX_PLY

    # Compute win-probability delta on unified mate+cp scale (mate = 99.9 / 0.1)
    w_before = _classification_win_percent(cp_before, mate_before)
    w_after = _classification_win_percent(cp_after, mate_after)
    delta_w = max(0.0, w_before - w_after)

    # 1. Book Move (highest priority when in opening book and sound)
    if (
        allow_book
        and ply_number <= max_book_ply
        and fen_after
        and mate_before is None
        and mate_after is None
        and delta_w <= cls_cfg.BOOK_MAX_WIN_LOSS
        and is_book_position(fen_after)
    ):
        return "Book Move"

    # 2. Forced Move
    if is_only_legal_move:
        return "Forced Move"

    # 3. Brilliant Move (sound sacrifice, not already winning >= 90%, not losing after < 50%)
    if _evaluate_brilliant_move(
        cp_before=cp_before,
        cp_after=cp_after,
        mate_before=mate_before,
        mate_after=mate_after,
        played_uci=played_uci,
        board_before=board_before,
        multipv_lines=multipv_lines,
        opp_best_uci=opp_best_uci,
    ):
        return "Brilliant"

    # 4. Terminal checkmate delivered by the mover: always Best (or Great if not already winning)
    if mate_after == 0:
        if best_uci and played_uci == best_uci and _evaluate_great_move(
            cp_before=cp_before,
            cp_after=cp_after,
            mate_before=mate_before,
            mate_after=mate_after,
            multipv_lines=multipv_lines,
            board_before=board_before,
            played_uci=played_uci,
        ):
            return "Great Move"
        return "Best"

    # 5. Move played matches engine's top choice -> Great Move or Best
    if best_uci and played_uci == best_uci:
        if _evaluate_great_move(
            cp_before=cp_before,
            cp_after=cp_after,
            mate_before=mate_before,
            mate_after=mate_after,
            multipv_lines=multipv_lines,
            board_before=board_before,
            played_uci=played_uci,
        ):
            return "Great Move"
        return "Best"

    # 6. Mate-sequence rules:
    # 6a. Winning mate -> winning mate (shortening or keeping a forced mate)
    if mate_before is not None and mate_before > 0:
        if mate_after is not None and mate_after > 0:
            if mate_after <= mate_before - 1:
                return "Best"
            delay = mate_after - mate_before
            if delay <= cls_cfg.MATE_DELAY_GOOD_MAX:
                return "Good"
            return "Inaccuracy"

        # 6b. Lost forced mate: win% after >= 60% -> Miss; < 60% -> Blunder
        if w_after >= cls_cfg.MATE_LOST_WIN_AFTER_MIN:
            return "Miss"
        return "Blunder"

    # 7. Miss: opponent's previous move was a Mistake/Blunder (delta_w >= MISS_PREV_LOSS),
    # mover had a clearly better position (w_before >= MISS_MIN_WIN_BEFORE), and
    # played move gives up >= MISS_MIN_LOSS without being a huge Blunder (> MISS_MAX_LOSS).
    if (
        prev_opp_delta_w is not None
        and prev_opp_delta_w >= cls_cfg.MISS_PREV_LOSS
        and w_before >= cls_cfg.MISS_MIN_WIN_BEFORE
        and cls_cfg.MISS_MIN_LOSS <= delta_w <= cls_cfg.MISS_MAX_LOSS
    ):
        return "Miss"

    # 8. Standard win-probability-based classification (unified mate + cp scale)
    if w_after >= w_before or delta_w <= cls_cfg.EXCELLENT_MAX_WIN_LOSS:
        return "Excellent"
    elif delta_w <= cls_cfg.GOOD_MAX_WIN_LOSS:
        return "Good"
    elif delta_w <= cls_cfg.INACCURACY_MAX_WIN_LOSS:
        return "Inaccuracy"
    elif delta_w <= cls_cfg.MISTAKE_MAX_WIN_LOSS:
        return "Mistake"
    else:
        return "Blunder"


def material_count(board: chess.Board) -> dict:
    """Return material totals and the signed difference (White - Black)."""
    white_total = 0
    black_total = 0
    captured = {"white_captured": [], "black_captured": []}

    for piece_type, value in PIECE_VALUES.items():
        white_total += value * len(board.pieces(piece_type, chess.WHITE))
        black_total += value * len(board.pieces(piece_type, chess.BLACK))

    starting_counts = {chess.PAWN: 8, chess.KNIGHT: 2, chess.BISHOP: 2, chess.ROOK: 2, chess.QUEEN: 1}
    piece_symbols = {chess.PAWN: "P", chess.KNIGHT: "N", chess.BISHOP: "B", chess.ROOK: "R", chess.QUEEN: "Q"}

    for piece_type, start_count in starting_counts.items():
        white_missing = start_count - len(board.pieces(piece_type, chess.WHITE))
        black_missing = start_count - len(board.pieces(piece_type, chess.BLACK))
        captured["black_captured"].extend([piece_symbols[piece_type]] * max(white_missing, 0))
        captured["white_captured"].extend([piece_symbols[piece_type]] * max(black_missing, 0))

    return {
        "white_material": white_total,
        "black_material": black_total,
        "difference": white_total - black_total,
        "white_captured": captured["white_captured"],
        "black_captured": captured["black_captured"],
    }


def position_flags(board: chess.Board) -> dict:
    return {
        "turn": "white" if board.turn == chess.WHITE else "black",
        "is_check": board.is_check(),
        "is_checkmate": board.is_checkmate(),
        "is_stalemate": board.is_stalemate(),
        "is_insufficient_material": board.is_insufficient_material(),
        "is_seventyfive_moves": board.is_seventyfive_moves(),
        "is_fivefold_repetition": board.is_fivefold_repetition(),
        "can_claim_threefold_repetition": board.can_claim_threefold_repetition(),
        "can_claim_fifty_moves": board.can_claim_fifty_moves(),
        "is_game_over": board.is_game_over(),
        "legal_move_count": board.legal_moves.count(),
    }


def analyze_position(fen: str, depth: int | None = None, multipv: int | None = None) -> dict:
    """Full analysis payload for a single position: engine lines + game state."""
    board = chess.Board(fen)
    lines = engine_service.analyze_fen(fen, depth=depth, multipv=multipv)

    return {
        "fen": fen,
        "engine_lines": [line.to_dict() for line in lines],
        "material": material_count(board),
        "position_flags": position_flags(board),
    }


def _analyze_move_with_lines(
    fen_before: str,
    move_uci: str,
    depth: int | None = None,
    lines_before: list[EngineLine] | None = None,
    board_before: chess.Board | None = None,
    multipv: int | None = None,
    game: object | None = None,
    allow_book: bool = True,
    prev_opp_delta_w: float | None = None,
) -> tuple[dict, list[EngineLine]]:
    """
    Internal helper that analyzes a move and returns both the move analysis
    dict and the resulting position's engine lines (to allow chaining evaluations).
    """
    depth = depth or engine_service.analysis_depth
    multipv = multipv or engine_service.analysis_multipv

    if board_before is None:
        board_before = chess.Board(fen_before)
    else:
        board_before = board_before.copy()
    white_to_move = board_before.turn == chess.WHITE
    legal_move_count = board_before.legal_moves.count()

    if lines_before is None:
        lines_before = engine_service.analyze_board(
            board_before, depth=depth, multipv=multipv, game=game
        )

    best_before = lines_before[0] if lines_before else None
    eval_cp_before_w = best_before.eval_cp if best_before else None
    eval_mate_before_w = best_before.eval_mate if best_before else None

    # Mover perspective for position before move
    if eval_mate_before_w is not None:
        mate_before_mover = eval_mate_before_w if white_to_move else -eval_mate_before_w
    else:
        mate_before_mover = None

    cp_before = _signed_cp_for_side(
        eval_cp_before_w,
        eval_mate_before_w,
        white_to_move,
    )

    move = chess.Move.from_uci(move_uci)
    if move not in board_before.legal_moves:
        raise ValueError(f"Illegal move '{move_uci}' for position '{fen_before}'")

    move_san = board_before.san(move)
    board_after = board_before.copy()
    board_after.push(move)
    fen_after = board_after.fen()

    # Check terminal state of board_after
    is_checkmate_after = board_after.is_checkmate()
    is_stalemate_after = board_after.is_stalemate() or board_after.is_insufficient_material()

    if is_checkmate_after:
        # The mover delivered checkmate! Mover won!
        eval_mate_after_w = 0
        eval_cp_after_w = None
        mate_after_mover = 0
        cp_after = 3000
        lines_after = [
            EngineLine(
                multipv_rank=1,
                eval_cp=None,
                eval_mate=0,
                best_move_uci=None,
                best_move_san=None,
                depth=depth,
            )
        ]
        best_after = lines_after[0]
    elif is_stalemate_after:
        eval_mate_after_w = None
        eval_cp_after_w = 0
        mate_after_mover = None
        cp_after = 0
        lines_after = [
            EngineLine(
                multipv_rank=1,
                eval_cp=0,
                eval_mate=None,
                best_move_uci=None,
                best_move_san=None,
                depth=depth,
            )
        ]
        best_after = lines_after[0]
    else:
        lines_after = engine_service.analyze_board(
            board_after, depth=depth, multipv=multipv, game=game
        )
        best_after = lines_after[0] if lines_after else None
        eval_cp_after_w = best_after.eval_cp if best_after else None
        eval_mate_after_w = best_after.eval_mate if best_after else None

        if eval_mate_after_w is not None:
            mate_after_mover = eval_mate_after_w if white_to_move else -eval_mate_after_w
        else:
            mate_after_mover = None

        cp_after_raw = _signed_cp_for_side(
            eval_cp_after_w,
            eval_mate_after_w,
            not white_to_move,
        )
        cp_after = -cp_after_raw  # flip back to the mover's perspective

    ply_number = 2 * (board_before.fullmove_number - 1) + (1 if white_to_move else 2)

    multipv_lines = lines_before if (lines_before and len(lines_before) >= 2) else None
    opp_best_uci = best_after.best_move_uci if best_after else None

    classification = classify_move(
        cp_before=cp_before,
        cp_after=cp_after,
        played_uci=move_uci,
        best_uci=best_before.best_move_uci if best_before else None,
        is_only_legal_move=legal_move_count == 1,
        ply_number=ply_number,
        mate_before=mate_before_mover,
        mate_after=mate_after_mover,
        is_stalemate=is_stalemate_after,
        multipv_lines=multipv_lines,
        board_before=board_before,
        fen_after=fen_after,
        allow_book=allow_book,
        opp_best_uci=opp_best_uci,
        prev_opp_delta_w=prev_opp_delta_w,
    )

    move_delta_w = max(
        0.0,
        _classification_win_percent(cp_before, mate_before_mover)
        - _classification_win_percent(cp_after, mate_after_mover),
    )

    result = {
        "move_san": move_san,
        "move_uci": move_uci,
        "ply_number": ply_number,
        "side": "white" if white_to_move else "black",
        "fen_before": fen_before,
        "fen_after": fen_after,
        "classification": classification,
        "delta_w": move_delta_w,
        "eval_cp_before": eval_cp_before_w,
        "eval_mate_before": eval_mate_before_w,
        "eval_cp_after": eval_cp_after_w,
        "eval_mate_after": eval_mate_after_w,
        "best_move_uci": best_before.best_move_uci if best_before else None,
        "best_move_san": best_before.best_move_san if best_before else None,
        "material": material_count(board_after),
        "position_flags": position_flags(board_after),
    }
    return result, lines_after


def analyze_move(
    fen_before: str,
    move_uci: str,
    depth: int | None = None,
    lines_before: list[EngineLine] | None = None,
    prev_opp_delta_w: float | None = None,
    allow_book: bool = True,
) -> dict:
    """
    Analyze the position both before and after a played move, and classify
    the move quality. Used by the "auto analysis on every move" feature.
    """
    result, _ = _analyze_move_with_lines(
        fen_before=fen_before,
        move_uci=move_uci,
        depth=depth,
        lines_before=lines_before,
        allow_book=allow_book,
        prev_opp_delta_w=prev_opp_delta_w,
    )
    return result


def analyze_game_sequential(
    moves: list[dict | Any],
    depth: int | None = None,
    multipv: int | None = None,
) -> list[dict]:
    """
    Sequentially analyze a series of consecutive moves in a game.
    Preserves real move history (move_stack) for repetition / 50-move awareness,
    sends a fresh game token so Stockfish resets hash (ucinewgame) per game,
    and reuses the resulting evaluation as the 'before' evaluation for the next move.
    """
    results: list[dict] = []
    prev_fen: str | None = None
    prev_lines: list[EngineLine] | None = None
    prev_opp_delta_w: float | None = None
    history_board: chess.Board | None = None
    game_token = object()
    in_book = True

    for item in moves:
        if isinstance(item, dict):
            fen_before = item.get("fen_before")
            move_uci = item.get("move_uci")
        else:
            fen_before = getattr(item, "fen_before", None)
            move_uci = getattr(item, "move_uci", None)

        if not fen_before or not move_uci:
            prev_fen = None
            prev_lines = None
            prev_opp_delta_w = None
            history_board = None
            continue

        try:
            reuse_lines = None
            if prev_fen is not None and prev_lines is not None:
                if fen_before == prev_fen:
                    reuse_lines = prev_lines
                else:
                    try:
                        if chess.Board(fen_before).fen() == prev_fen:
                            reuse_lines = prev_lines
                    except ValueError:
                        pass

            if history_board is None or history_board.fen() != chess.Board(fen_before).fen():
                history_board = chess.Board(fen_before)

            res, lines_after = _analyze_move_with_lines(
                fen_before=fen_before,
                move_uci=move_uci,
                depth=depth,
                lines_before=reuse_lines,
                board_before=history_board,
                multipv=multipv,
                game=game_token,
                allow_book=in_book,
                prev_opp_delta_w=prev_opp_delta_w,
            )
            if res["classification"] != "Book Move" and not is_book_position(res["fen_after"]):
                in_book = False
            elif res["ply_number"] >= Config.BOOK_MAX_PLY:
                in_book = False
            results.append(res)
            history_board.push(chess.Move.from_uci(move_uci))
            prev_fen = res["fen_after"]
            prev_lines = lines_after
            prev_opp_delta_w = res.get("delta_w")
        except Exception as exc:
            logger.warning("Error evaluating move '%s' on '%s': %s", move_uci, fen_before, exc)
            prev_fen = None
            prev_lines = None
            prev_opp_delta_w = None
            history_board = None
            continue

    return results
