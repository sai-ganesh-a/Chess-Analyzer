"""Utilities for converting engine evaluations into display-friendly forms."""

from __future__ import annotations


def format_eval(eval_cp: int | None, eval_mate: int | None) -> str:
    """Format an evaluation as a human-readable string, e.g. '+1.35' or '#-3'."""
    if eval_mate is not None:
        return f"#{eval_mate}" if eval_mate > 0 else f"#{eval_mate}"
    if eval_cp is None:
        return "0.00"
    pawns = eval_cp / 100.0
    sign = "+" if pawns > 0 else ""
    return f"{sign}{pawns:.2f}"


def eval_bar_percentage(eval_cp: int | None, eval_mate: int | None, clamp_cp: int = 1000) -> float:
    """
    Convert an evaluation (White's POV) into a 0-100 percentage for a vertical
    evaluation bar, where 50 = equal, 100 = White winning, 0 = Black winning.
    """
    if eval_mate is not None:
        return 100.0 if eval_mate > 0 else 0.0
    if eval_cp is None:
        return 50.0
    clamped = max(-clamp_cp, min(clamp_cp, eval_cp))
    return 50.0 + (clamped / clamp_cp) * 50.0


CLASSIFICATION_COLORS = {
    "Brilliant": "#26c2a3",
    "Great Move": "#5b9bd5",
    "Best": "#8fce00",
    "Excellent": "#a9d751",
    "Good": "#c9d94a",
    "Book Move": "#b58863",
    "Inaccuracy": "#f5c542",
    "Mistake": "#f28c28",
    "Blunder": "#e03c3c",
    "Miss": "#e07c3c",
    "Forced Move": "#9e9e9e",
}


def classification_color(label: str) -> str:
    return CLASSIFICATION_COLORS.get(label, "#9e9e9e")
