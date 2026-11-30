"""
Move Classification Thresholds & Rules Configuration
====================================================

Single source of truth for all thresholds used by ``classify_move`` and its
Brilliant / Great Move detectors. All win-probability values are expressed in
percentage points (0.0 to 100.0) from the mover's perspective.
"""

# Standard win-probability loss (Delta-W in percentage points) thresholds
EXCELLENT_MAX_WIN_LOSS = 2.0      # Delta-W <= 2.0% (or eval-preserving/improving) -> Excellent
GOOD_MAX_WIN_LOSS = 6.0           # Delta-W <= 6.0% -> Good
INACCURACY_MAX_WIN_LOSS = 12.0    # Delta-W <= 12.0% -> Inaccuracy
MISTAKE_MAX_WIN_LOSS = 25.0       # Delta-W <= 25.0% -> Mistake
BLUNDER_MAX_WIN_LOSS = 100.0      # Delta-W > 25.0% -> Blunder

# Opening book eligibility ceiling (must not mask Inaccuracy/Mistake/Blunder)
BOOK_MAX_WIN_LOSS = 6.0           # Maximum win% loss for a move in the book to be labeled Book Move

# Mate-sequence and decisive-swing thresholds (centipawns from mover's POV)
MATE_DELAY_GOOD_MAX = 2           # Delaying a forced mate by <= 2 moves -> Good (else Inaccuracy)
MATE_LOST_WINNING_CP_MIN = 300    # Leaving forced mate while keeping >= +300 cp -> Good/Inaccuracy
MATE_LOST_GOOD_CP_MIN = 600       # Leaving forced mate while keeping >= +600 cp -> Good
WINNING_CP_THRESHOLD = 300        # >= +300 cp (or forced mate) counts as winning before the move
LOSING_CP_THRESHOLD = -200        # <= -200 cp (or opponent forced mate) counts as losing after move
WAS_LOSING_CP_THRESHOLD = -300    # <= -300 cp (or opponent forced mate) counts as losing before move
DRAWN_CP_BAND = 75                # [-75, +75] cp (or stalemate) counts as genuinely drawn
MISSED_WIN_MIN_CP_LOSS = 200      # Minimum cp drop for winning -> drawn to be labeled Missed win

# Great Move thresholds (MultiPV win% from mover's perspective)
GREAT_GAP = 10.0                  # Minimum win%(top move) - win%(second best) for an only-move Great
GREAT_MAX_WIN_BEFORE = 90.0       # Great is disallowed if mover's win% before the move >= 90%
OUTCOME_LOSING_WIN_MAX = 40.0     # Win% < 40% is considered losing for outcome-change detection
OUTCOME_EQUAL_WIN_MAX = 60.0      # 40% <= Win% <= 60% is equal; > 60% is winning

# Brilliant Move thresholds (sound tactical/positional sacrifice)
BRILLIANT_MAX_LOSS = 2.0          # Maximum win% loss (Delta-W <= 2.0%) for a Brilliant move
BRILLIANT_MAX_WIN_BEFORE = 90.0   # Brilliant is disallowed if mover's win% before the move >= 90%
BRILLIANT_MIN_WIN_AFTER = 50.0    # Brilliant requires mover's win% after the move >= 50% (not losing)
SACRIFICE_MIN_CP = 200            # Minimum net material deficit (in cp, 200 = 2 pawns) after best reply
