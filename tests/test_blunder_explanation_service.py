"""
Unit tests for blunder_explanation_service.
"""
from unittest.mock import MagicMock
import pytest
from app.services.blunder_explanation_service import explain_blunder, _EXPLANATION_CACHE

def test_explain_blunder_with_mocked_gemini(monkeypatch):
    _EXPLANATION_CACHE.clear()

    # Mock _call_gemini
    mock_call_gemini = MagicMock(return_value="""
    1. The Idea: Attempted active piece development.
    2. The Flaw: Walked into immediate tactical pin costing 250 centipawns.
    3. The Better Way: d6 solidifies the central pawn structure and preserves the position.
    4. Key Takeaway: Always evaluate opponent tactical responses before developing into contested territory.
    """)

    monkeypatch.setattr("app.services.blunder_explanation_service._call_gemini", mock_call_gemini)

    fen = "rnbqkbnr/pp1ppppp/8/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2"
    explanation = explain_blunder(
        fen_before=fen,
        played_san="Nf6",
        played_uci="g8f6",
        ply_number=4,
        classification="Blunder",
        eval_cp_before=20,
        eval_cp_after=270,
        best_move_san="d6",
        best_move_uci="d7d6",
    )

    assert "Attempted active piece development" in explanation["explanation"]
    assert explanation["centipawn_loss"] > 0
    assert explanation["best_move_san"] == "d6"

    # Verify cached call does not invoke _call_gemini a second time
    mock_call_gemini.reset_mock()
    cached_explanation = explain_blunder(
        fen_before=fen,
        played_san="Nf6",
        played_uci="g8f6",
        ply_number=4,
        classification="Blunder",
        eval_cp_before=20,
        eval_cp_after=270,
        best_move_san="d6",
        best_move_uci="d7d6",
    )
    assert cached_explanation["cached"] is True
    mock_call_gemini.assert_not_called()

def test_explain_blunder_missing_api_key(monkeypatch):
    _EXPLANATION_CACHE.clear()
    from app.services.ai_commentary_service import AIUnavailableError

    def raise_unavailable(*args, **kwargs):
        raise AIUnavailableError("GEMINI_API_KEY is not configured.")

    monkeypatch.setattr("app.services.blunder_explanation_service._call_gemini", raise_unavailable)

    fen = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
    explanation = explain_blunder(
        fen_before=fen,
        played_san="Bc4",
        played_uci="f1c4",
        ply_number=5,
        classification="Mistake",
        eval_cp_before=30,
        eval_cp_after=-120,
        best_move_san="Bb5",
        best_move_uci="f1b5",
    )

    assert explanation is not None
    assert explanation["ai_available"] is False
    assert "Bc4" in explanation["explanation"]
    assert "Mistake" in explanation["explanation"]
