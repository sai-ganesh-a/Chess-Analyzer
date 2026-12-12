# Chess Analysis Pipeline & Classification Reference

This document describes the chess evaluation, move classification, and accuracy/ACPL pipeline implemented in this repository.

---

## 1. Analysis Pipeline

1. **Input Parsing (`app/services/pgn_service.py`, `app/utils/chess_utils.py`)**
   - PGNs or custom FEN + move lists are parsed into ordered move dictionaries with `ply_number`, `side` (`"white"` or `"black"`, derived from `fen_before` rather than ply parity), `move_san`, `move_uci`, `fen_before`, and `fen_after`.
   - `ply_number` starts at `2 * (fullmove_number - 1) + (1 if white else 2)` so custom-FEN games preserve correct move numbering.

2. **Engine Search (`app/services/engine_service.py`, `app/config.py`)**
   - All game-review paths (batch `analyze_game_sequential`, live `/api/analyze_move`, and report generation) use `ANALYSIS_DEPTH = 16`, `ANALYSIS_MULTIPV = 3`, and `STOCKFISH_THREADS = 1` (with a 30s safety timeout and no short movetime cap) for deterministic searches.
   - `analyze_game_sequential` maintains a real `chess.Board` with full `move_stack` history (preserving repetition and 50-move rule awareness), sends `ucinewgame` at the start of each game via a per-game token, and reuses `lines_after` as `lines_before` for the next ply (`<= N + 1` engine evaluations for an `N`-ply game).
   - Live per-move play (`analysis.js` -> `POST /api/analyze_move` -> `analysis_service.analyze_move`) passes `prev_opp_delta_w` and `allow_book` sequentially so live labels match batch review.

3. **Opening Book Detection (`app/services/opening_service.py`, `scripts/build_book.py`)**
   - `app/static/data/opening_book.json` is built offline from Lichess `chess-openings` (`a.tsv`–`e.tsv`, CC0-1.0) and keyed by 4-field EPD (pieces, side to move, castling rights, en passant square) so transpositions are recognized.
   - Exact terminal lines are indexed first; intermediate positions inherit the deepest already-reached terminal opening along the line.
   - Once a game leaves the book (`not is_book_position(fen_after)` or `ply_number >= BOOK_MAX_PLY`), `allow_book` is set to `False` for the remainder of the game.

4. **Move Classification (`app/services/analysis_service.py`)**
   - `classify_move(...)` evaluates each move from the mover's perspective using the unified win% scale (`_classification_win_percent`) and returns one of 11 labels.

5. **Accuracy & ACPL Aggregation (`app/services/accuracy_service.py`)**
   - `calculate_game_accuracies(moves)` computes per-color accuracy and ACPL and is shared by `generate_game_performance_report`, `compute_phase_metrics`, `player_statistics_service`, `chesscom_service`, `scripts/print_analysis.py`, and `scripts/compare_report.py`.

---

## 2. Evaluation Perspective Rules

- **Storage & Engine Convention:** All persisted evaluations (`eval_cp`, `eval_mate`, `eval_cp_before`, `eval_mate_before`) and `EngineLine` values are stored from **White's perspective**:
  - Positive `eval_cp` / `eval_mate > 0` = advantage / forced mate for White.
  - Negative `eval_cp` / `eval_mate < 0` = advantage / forced mate for Black.
- **Terminal Checkmate (`eval_mate == 0`):**
  - `eval_mate = 0` means the side to move in `fen_after` is checkmated.
  - `checkmate_winner_from_fen(fen_after)` (`app/utils/eval_utils.py`, mirrored in `app/static/js/eval_utils.js`) inspects the side to move in `fen_after` and returns the opposite color as the winner (`"white"` -> `1-0` / `100%`, `"black"` -> `0-1` / `0%`), never `#0`.
- **Mover Normalization (`normalize_eval_for_ply`, `_signed_cp_for_side`):**
  - Before computing `delta_w`, `loss_cp`, or classifying a move, evaluations are converted to the **mover's perspective** (unchanged for White, negated for Black) using `is_white_move_from_move(move)` (`fen_before` turn, or explicit `side`, with ply parity only as a last-resort fallback).
- **Win% Mapping:**
  - Centipawns: `Win%(cp) = 100.0 / (1 + exp(-0.00368208 * cp))`
  - Classification & game aggregation mate scale: `MATE_WIN_CAP = 99.9` (forced mate for mover) and `MATE_LOSS_FLOOR = 0.1` (forced mate against mover). Terminal checkmate in the game win% sequence is `100.0` (White wins) or `0.0` (Black wins).

---

## 3. Classification Rules & Priority Order

`classify_move` evaluates rules in strict priority order:

1. **Book Move:** `allow_book` is True, `ply_number <= BOOK_MAX_PLY`, `mate_before is None`, `mate_after is None`, `delta_w <= BOOK_MAX_WIN_LOSS`, and `is_book_position(fen_after)` is True.
2. **Forced Move:** `is_only_legal_move` is True (only one legal move existed).
3. **Brilliant:** `_evaluate_brilliant_move` passes:
   - Not already winning (`w_before < BRILLIANT_MAX_WIN_BEFORE`, no existing `mate_before > 0`),
   - Sound after (`w_after >= BRILLIANT_MIN_WIN_AFTER` and `delta_w <= BRILLIANT_MAX_LOSS`),
   - Not a trivial recapture or immediate checkmate,
   - Leaves a hanging/underdefended piece on the destination square and incurs a net material deficit `<= -SACRIFICE_MIN_CP` after the opponent's best reply (`opp_best_uci` or `m1.pv_uci[1]`).
4. **Checkmate Delivered (`mate_after == 0`):** **Great Move** if `played_uci == best_uci` and `_evaluate_great_move` passes; otherwise **Best**.
5. **Top Engine Move (`played_uci == best_uci`):**
   - **Great Move** if `_evaluate_great_move` passes: requires `len(multipv_lines) >= 2`, `GREAT_MIN_WIN_BEFORE <= w_before < GREAT_MAX_WIN_BEFORE`, no existing `mate_before > 0`, not a trivial recapture, and either `(w_1 - w_2) >= GREAT_GAP` (only-move gap) or `M1` improves the outcome class (`losing < 40%`, `equal 40–60%`, `winning > 60%`) over `M2`.
   - Otherwise **Best**.
6. **Mate-Sequence Rules (`mate_before > 0`):**
   - Kept mate (`mate_after > 0`): `mate_after <= mate_before - 1` -> **Best**; delay `<= MATE_DELAY_GOOD_MAX` -> **Good**; larger delay -> **Inaccuracy**.
   - Lost forced mate (`mate_after is None` or `mate_after < 0`): `w_after >= MATE_LOST_WIN_AFTER_MIN` -> **Miss**; otherwise **Blunder**.
7. **Miss:** Opponent's previous move had `prev_opp_delta_w >= MISS_PREV_LOSS`, mover had `w_before >= MISS_MIN_WIN_BEFORE`, and `MISS_MIN_LOSS <= delta_w <= MISS_MAX_LOSS`. (Losses `> MISS_MAX_LOSS` remain **Blunder**.)
8. **Standard Win%-Loss Scale (`delta_w = max(0, w_before - w_after)`):**
   - `w_after >= w_before` or `delta_w <= EXCELLENT_MAX_WIN_LOSS` -> **Excellent**
   - `delta_w <= GOOD_MAX_WIN_LOSS` -> **Good**
   - `delta_w <= INACCURACY_MAX_WIN_LOSS` -> **Inaccuracy**
   - `delta_w <= MISTAKE_MAX_WIN_LOSS` -> **Mistake**
   - Otherwise -> **Blunder**

### Game Accuracy & ACPL (`accuracy_service.py`)
- **Per-move accuracy:** `clamp(103.1668 * exp(-0.04354 * delta_w) - 3.1669, 0, 100)`; `Best`, `Great Move`, and `Brilliant` are `100.0`.
- **Exclusions:** `Book Move` and `Forced Move` are excluded from both game accuracy and ACPL averages. If a side has 0 counted moves, `accuracy` and `acpl` are `None` (displayed as `"-"` in the UI).
- **Lichess-style aggregate:** For each counted move `k`, compute sliding-window population standard deviation of the White-perspective `win%` sequence (window size `clamp(floor(plies / 10), ACC_WINDOW_MIN, ACC_WINDOW_MAX)`), clamped to `[ACC_WEIGHT_MIN, ACC_WEIGHT_MAX]`. Combine `weighted_mean` and `harmonic_mean` (with floor `ACC_HARMONIC_FLOOR`): `game_accuracy = (weighted_mean + harmonic_mean) / 2`.
- **ACPL:** Mean of `min(cpl, ACPL_MAX_MOVE_LOSS)` over counted moves.

---

## 4. Constants in `app/config/classification_config.py`

| Constant | Default | Meaning |
|---|---|---|
| `EXCELLENT_MAX_WIN_LOSS` | `3.0` | Max win% loss for **Excellent** |
| `GOOD_MAX_WIN_LOSS` | `6.0` | Max win% loss for **Good** |
| `INACCURACY_MAX_WIN_LOSS` | `10.0` | Max win% loss for **Inaccuracy** |
| `MISTAKE_MAX_WIN_LOSS` | `25.0` | Max win% loss for **Mistake** |
| `BLUNDER_MAX_WIN_LOSS` | `100.0` | Upper bound for **Blunder** (`> MISTAKE_MAX_WIN_LOSS`) |
| `BOOK_MAX_WIN_LOSS` | `20.0` | Max win% loss allowed for a **Book Move** |
| `MATE_WIN_CAP` | `99.9` | Win% for forced mate in mover's favor (`mate >= 0`) |
| `MATE_LOSS_FLOOR` | `0.1` | Win% for forced mate against mover (`mate < 0`) |
| `MATE_DELAY_GOOD_MAX` | `2` | Max mate delay (in moves) still rated **Good** |
| `MATE_LOST_WIN_AFTER_MIN` | `60.0` | Min win% after losing forced mate to be **Miss** (else **Blunder**) |
| `MISS_PREV_LOSS` | `10.0` | Min opponent win% loss on previous ply for **Miss** |
| `MISS_MIN_WIN_BEFORE` | `30.0` | Min mover win% before the move for **Miss** |
| `MISS_MIN_LOSS` | `8.0` | Min win% loss vs best move for **Miss** |
| `MISS_MAX_LOSS` | `30.0` | Max win% loss for **Miss**; larger drops stay **Blunder** |
| `GREAT_GAP` | `10.0` | Min `win%(M1) - win%(M2)` for an only-move **Great Move** |
| `GREAT_MIN_WIN_BEFORE` | `50.0` | Min `win%_before` allowed for **Great Move** |
| `GREAT_MAX_WIN_BEFORE` | `90.0` | Max `win%_before` allowed for **Great Move** |
| `OUTCOME_LOSING_WIN_MAX` | `40.0` | Upper win% bound for "losing" outcome class |
| `OUTCOME_EQUAL_WIN_MAX` | `60.0` | Upper win% bound for "equal" outcome class (`> 60%` is winning) |
| `BRILLIANT_MAX_LOSS` | `2.0` | Max win% loss allowed for **Brilliant** |
| `BRILLIANT_MAX_WIN_BEFORE` | `90.0` | Max `win%_before` allowed for **Brilliant** |
| `BRILLIANT_MIN_WIN_AFTER` | `50.0` | Min `win%_after` required for **Brilliant** |
| `SACRIFICE_MIN_CP` | `200` | Min net material deficit (in cp) after best reply for **Brilliant** |
| `ACC_WEIGHT_MIN` | `0.5` | Min volatility weight per move in accuracy aggregation |
| `ACC_WEIGHT_MAX` | `12.0` | Max volatility weight per move in accuracy aggregation |
| `ACC_WINDOW_MIN` | `2` | Min sliding window size (plies) for volatility stdev |
| `ACC_WINDOW_MAX` | `8` | Max sliding window size (plies) for volatility stdev |
| `ACC_HARMONIC_FLOOR` | `1.0` | Floor applied to move accuracy in harmonic mean denominator |
| `ACPL_MAX_MOVE_LOSS` | `1000` | Per-move centipawn-loss cap used in game ACPL |

---

## 5. Running Tests & Comparison Reports

- **Full Python test suite** (requires Stockfish binary access):
  ```powershell
  python -m pytest -v
  ```
- **Frontend JS checks:**
  ```powershell
  node tests/test_frontend_eval_handling.js
  ```
- **Baseline single-game table:**
  ```powershell
  python scripts/print_analysis.py --pgn tests/data/scholars_mate.pgn
  ```
- **Chess.com calibration CSVs & distribution summary (6-game benchmark):**
  ```powershell
  python scripts/compare_report.py tests/data/mygames/reviewed_6_games.pgn --out-dir tests/compare --chesscom --quiet-rows
  ```
  See [docs/CALIBRATION_REPORT.md](CALIBRATION_REPORT.md) for the full 6-game benchmark output and candidate tuning notes.
