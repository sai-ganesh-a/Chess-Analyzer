"""
Move Classification Thresholds & Rules Configuration
====================================================

Single source of truth for all thresholds used by ``classify_move`` and its
Brilliant / Great Move detectors. All win-probability values are expressed in
percentage points (0.0 to 100.0) from the mover's perspective.
"""

# Standard win-probability loss (Delta-W in percentage points) thresholds
EXCELLENT_MAX_WIN_LOSS = 3.0      # Delta-W <= 3.0% (or eval-preserving/improving) -> Excellent
GOOD_MAX_WIN_LOSS = 6.0           # Delta-W <= 6.0% -> Good
INACCURACY_MAX_WIN_LOSS = 10.0    # Delta-W <= 10.0% -> Inaccuracy
MISTAKE_MAX_WIN_LOSS = 25.0       # Delta-W <= 25.0% -> Mistake
BLUNDER_MAX_WIN_LOSS = 100.0      # Delta-W > 25.0% -> Blunder

# Opening book eligibility ceiling (must not mask Inaccuracy/Mistake/Blunder)
BOOK_MAX_WIN_LOSS = 20.0          # Maximum win% loss for a move in the book to be labeled Book Move

# Mate-sequence and Miss thresholds (win% scale from mover's POV)
MATE_WIN_CAP = 99.9               # Win% assigned to forced mate for the mover (mate >= 0)
MATE_LOSS_FLOOR = 0.1             # Win% assigned to forced mate against the mover (mate < 0)
MATE_DELAY_GOOD_MAX = 2           # Delaying a forced mate by <= 2 moves -> Good (else Inaccuracy)
MATE_LOST_WIN_AFTER_MIN = 60.0    # Losing forced mate while keeping win% >= 60% -> Miss (else Blunder)
MISS_PREV_LOSS = 10.0             # Opponent's previous move win% loss >= 10% (Mistake/Blunder)
MISS_MIN_WIN_BEFORE = 30.0        # Mover had at least 30% win% before the move (catches missed equalizing/winning shots)
MISS_MIN_LOSS = 8.0               # Minimum win% loss vs best move to be labeled Miss
MISS_MAX_LOSS = 30.0              # Maximum win% loss for Miss; larger losses remain Blunder

# Great Move thresholds (MultiPV win% from mover's perspective)
GREAT_GAP = 10.0                  # Minimum win%(top move) - win%(second best) for an only-move Great
GREAT_MIN_WIN_BEFORE = 50.0       # Great is disallowed if the mover's win% before the move is < 50%
GREAT_MAX_WIN_BEFORE = 90.0       # Great is disallowed if mover's win% before the move >= 90%
OUTCOME_LOSING_WIN_MAX = 40.0     # Win% < 40% is considered losing for outcome-change detection
OUTCOME_EQUAL_WIN_MAX = 60.0      # 40% <= Win% <= 60% is equal; > 60% is winning

# Brilliant Move thresholds (sound tactical/positional sacrifice)
BRILLIANT_MAX_LOSS = 2.0          # Maximum win% loss (Delta-W <= 2.0%) for a Brilliant move
BRILLIANT_MAX_WIN_BEFORE = 90.0   # Brilliant is disallowed if mover's win% before the move >= 90%
BRILLIANT_MIN_WIN_AFTER = 50.0    # Brilliant requires mover's win% after the move >= 50% (not losing)
SACRIFICE_MIN_CP = 200            # Minimum net material deficit (in cp, 200 = 2 pawns) after best reply

# Game accuracy aggregation (Lichess-style volatility-weighted + harmonic mean)
ACC_WEIGHT_MIN = 0.5              # Minimum volatility weight per move
ACC_WEIGHT_MAX = 12.0             # Maximum volatility weight per move
ACC_WINDOW_MIN = 2                # Minimum sliding window size for volatility std-dev
ACC_WINDOW_MAX = 8                # Maximum sliding window size for volatility std-dev
ACC_HARMONIC_FLOOR = 1.0          # Floor for move accuracy in harmonic mean denominator
ACPL_MAX_MOVE_LOSS = 1000         # Maximum centipawn loss per move counted in game ACPL
