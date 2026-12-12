# ChessLab 6-Game Calibration Report

Baseline benchmark run of ChessLab's unmodified `ANALYSIS_DEPTH = 16`, `ANALYSIS_MULTIPV = 3` sequential analysis pipeline against `tests/data/mygames/reviewed_6_games.pgn`.

Command executed:
```powershell
python scripts/compare_report.py tests/data/mygames/reviewed_6_games.pgn --out-dir tests/compare --chesscom
```

---

## 1. Per-Game Accuracies, ACPL & Label Distributions

### Accuracies & ACPL

| # | Game | White Acc | White ACPL | White Moves | Black Acc | Black ACPL | Black Moves | CSV Output |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | `Huahini vs jack_sparrow1915` | 57.9% | 145.0 | 26 | 73.4% | 107.0 | 26 | `tests/compare/reviewed_6_games_g01_Huahini_vs_jack_sparrow1915.csv` |
| 2 | `xartht vs jack_sparrow1915` | 52.5% | 155.1 | 49 | 72.2% | 113.5 | 55 | `tests/compare/reviewed_6_games_g02_xartht_vs_jack_sparrow1915.csv` |
| 3 | `jack_sparrow1915 vs bonzifonzi` | 66.1% | 133.0 | 64 | 72.3% | 108.2 | 68 | `tests/compare/reviewed_6_games_g03_jack_sparrow1915_vs_bonzifonzi.csv` |
| 4 | `abhiisoffside vs jack_sparrow1915` | 100.0% | 7.7 | 10 | 74.8% | 182.2 | 10 | `tests/compare/reviewed_6_games_g04_abhiisoffside_vs_jack_sparrow1915.csv` |
| 5 | `scesalhose vs AJAY100K` | 88.0% | 35.2 | 40 | 70.8% | 85.8 | 38 | `tests/compare/reviewed_6_games_g05_scesalhose_vs_AJAY100K.csv` |
| 6 | `SHTCA vs s4sks30` | 91.7% | 23.3 | 26 | 81.3% | 82.6 | 26 | `tests/compare/reviewed_6_games_g06_SHTCA_vs_s4sks30.csv` |

### Classification Distribution (All 11 Labels)

| Game | Brilliant | Great | Best | Excellent | Good | Book | Inaccuracy | Mistake | Miss | Blunder | Forced | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `g01_Huahini_vs_jack_sparrow1915` | 0 | 6 | 11 | 11 | 8 | 2 | 7 | 5 | 0 | 4 | 1 | 55 |
| `g02_xartht_vs_jack_sparrow1915` | 0 | 4 | 31 | 32 | 13 | 1 | 9 | 5 | 5 | 5 | 5 | 110 |
| `g03_jack_sparrow1915_vs_bonzifonzi` | 0 | 9 | 38 | 37 | 19 | 3 | 10 | 7 | 6 | 6 | 3 | 138 |
| `g04_abhiisoffside_vs_jack_sparrow1915` | 0 | 1 | 12 | 1 | 2 | 5 | 3 | 1 | 0 | 0 | 0 | 25 |
| `g05_scesalhose_vs_AJAY100K` | 1 | 4 | 29 | 21 | 12 | 5 | 7 | 2 | 1 | 1 | 2 | 85 |
| `g06_SHTCA_vs_s4sks30` | 1 | 3 | 18 | 14 | 8 | 5 | 6 | 0 | 1 | 1 | 0 | 57 |
| **OVERALL** | **2** | **27** | **139** | **116** | **62** | **21** | **42** | **20** | **13** | **17** | **11** | **470** |
| **SHARE %** | **0%** | **6%** | **30%** | **25%** | **13%** | **4%** | **9%** | **4%** | **3%** | **4%** | **2%** | |

---

## 2. Side-by-Side Comparison Against Chess.com Ground Truth

> Note: Chess.com `chesscom_class` columns in `tests/compare/*.csv` are generated blank for manual/external population. Confirmed Chess.com Brilliant ground truth from the user's review is recorded below; remaining per-game Chess.com totals can be filled in directly from Chess.com Game Review.

| # | Game | ChessLab W / B Acc | Chess.com W / B Acc | ChessLab Brilliant (W / B) | Chess.com Brilliant (W / B) | Notes |
|---|---|---:|---:|---:|---:|---|
| 1 | `Huahini vs jack_sparrow1915` | 57.9% / 73.4% | _TBD_ | 0 / 0 | _TBD_ | Opening `1. g4` flagged as Mistake (15.23% win% loss) |
| 2 | `xartht vs jack_sparrow1915` | 52.5% / 72.2% | _TBD_ | 0 / 0 | _TBD_ | 110 plies; 5 Miss, 5 Blunder, 5 Forced |
| 3 | `jack_sparrow1915 vs bonzifonzi` | 66.1% / 72.3% | _TBD_ | 0 / 0 | _TBD_ | 138 plies; 9 Great, 6 Miss, 6 Blunder |
| 4 | `abhiisoffside vs jack_sparrow1915` | 100.0% / 74.8% | _TBD_ | 0 / 0 | _TBD_ | Short 25-ply game; White 0 mistakes/blunders |
| 5 | `scesalhose vs AJAY100K` | 88.0% / 70.8% | _TBD_ | 1 / 0 | **1 / 1** | White Brilliant matched on `9. Ne5`; Black `29... Bc2+` missed due to `BRILLIANT_MIN_WIN_AFTER = 50.0` |
| 6 | `SHTCA vs s4sks30` | 91.7% / 81.3% | _TBD_ | 1 / 0 | **1 / 0** | White Brilliant matched on `18. Bxf7+` (`0.00%` win% loss) |

---

## 3. Move-Level Audit Notes

### Game 5: `scesalhose vs AJAY100K`
- **Ply 17 (`9. Ne5`, White) -> `Brilliant`**
  - `best (SAN)`: `Ne5`, `eval_before`: `+0.27`, `eval_after`: `+0.26`, `win%_loss`: `0.09%`.
  - Sound knight outpost/sacrifice into the center; satisfies all `_evaluate_brilliant_move` gates.
- **Ply 19 (`10. Nxc6`, White) -> `Best`**
  - `best (SAN)`: `Nxc6`, `eval_before`: `+1.01`, `eval_after`: `+1.05`, `win%_loss`: `0.00%`.
  - Clean top-engine tactical follow-up; does not trigger Brilliant because there is no net material deficit after best reply.
- **Ply 21 (`11. Bxc6+`, White) -> `Great Move`**
  - `best (SAN)`: `Bxc6+`, `eval_before`: `+1.51`, `eval_after`: `+1.20`, `win%_loss`: `2.68%`.
  - Top engine move with a clear gap over the second-best move (`GREAT_GAP >= 10.0` or outcome class improvement).
- **Ply 58 (`29... Bc2+`, Black) -> `Good`**
  - `best (SAN)`: `Rb1+`, `eval_before`: `+6.88`, `eval_after`: `+8.27`, `win%_loss`: `2.81%`.
  - Chess.com awarded Brilliant to Black for `29... Bc2+`. ChessLab classified it as `Good` because:
    1. `win%_loss` is `2.81%` (`> BRILLIANT_MAX_LOSS = 2.0`), and
    2. Black is already severely behind (`+6.88` to `+8.27` for White, so Black's `win%_after` is ~`4.5%`, well below `BRILLIANT_MIN_WIN_AFTER = 50.0`).

### Game 6: `SHTCA vs s4sks30`
- **Ply 35 (`18. Bxf7+`, White) -> `Brilliant`**
  - `best (SAN)`: `Bxf7+`, `eval_before`: `+0.54`, `eval_after`: `+0.56`, `win%_loss`: `0.00%`.
  - Classic Greek/f7 bishop sacrifice; followed by `18... Rxf7` (`Inaccuracy`, `6.08%` loss) and `19. Rxa8` (`Great Move`, `0.00%` loss). Matches Chess.com's Brilliant award.

---

## 4. Candidate Tuning Table (`app/config/classification_config.py`)

> **Status:** Proposal only — no thresholds have been modified.

| Constant | Current Value | Proposed Value | Empirical Justification |
|---|---:|---:|---|
| `BRILLIANT_MAX_LOSS` | `2.0` | `3.5` | Allows near-optimal tactical sacrifices with minor depth-16 variance (e.g., `29... Bc2+` at `2.81%` loss) to qualify if other gates pass. |
| `BRILLIANT_MIN_WIN_AFTER` | `50.0` | `35.0` (or `50.0` kept) | Keeping `50.0` prevents desperate losing sacrifices; lowering to `35.0` would allow resource sacrifices in worse positions, though `+8.27` (`~4.5%` win%) would still require a separate "losing-position resource" rule if desired. |
| `GREAT_GAP` | `10.0` | `10.0` (keep) | `6%` Great Move share (`27 / 470` plies) is well-calibrated across all 6 games. |
| `MISS_MIN_LOSS` / `MISS_MAX_LOSS` | `10.0` / `30.0` | `10.0` / `30.0` (keep) | `3%` Miss share (`13 / 470` plies) cleanly separates missed tactical shots from full Blunders (`4%`). |
| `BOOK_MAX_WIN_LOSS` | `6.0` | `20.0` (applied 9B) | `1. f3` / `1. g4` book moves no longer prematurely penalized when within 20% win loss. |

---

## 5. Step 9B + 9D + 9E Finalized Calibration Results

### Finalized Constants (`app/config/classification_config.py`)
- `EXCELLENT_MAX_WIN_LOSS = 3.0` (Step 9B)
- `INACCURACY_MAX_WIN_LOSS = 10.0` (Step 9B)
- `BOOK_MAX_WIN_LOSS = 20.0` (Step 9B)
- `MISS_MIN_LOSS = 8.0` (Step 9B)
- `MISS_MIN_WIN_BEFORE = 30.0` (Step 9D)
- `GREAT_MIN_WIN_BEFORE = 50.0` (Step 9E)
- `_is_trivial_recapture`: `target_val >= PIECE_VALUES_CP[chess.KNIGHT] or attacker_val <= target_val` (Step 9B)

### 6-Game Distribution Summary (Post-Step 9E, `470` plies)

| Game | Brilliant | Great | Best | Excellent | Good | Book | Inaccuracy | Mistake | Miss | Blunder | Forced | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `g01_Huahini_vs_jack_sparrow1915` | 0 | 3 | 14 | 13 | 6 | 3 | 5 | 5 | 2 | 3 | 1 | 55 |
| `g02_xartht_vs_jack_sparrow1915` | 0 | 3 | 32 | 34 | 11 | 1 | 6 | 6 | 7 | 5 | 5 | 110 |
| `g03_jack_sparrow1915_vs_bonzifonzi` | 0 | 6 | 41 | 48 | 8 | 3 | 10 | 5 | 9 | 5 | 3 | 138 |
| `g04_abhiisoffside_vs_jack_sparrow1915` | 0 | 0 | 13 | 1 | 2 | 5 | 2 | 2 | 0 | 0 | 0 | 25 |
| `g05_scesalhose_vs_AJAY100K` | 1 | 1 | 32 | 25 | 8 | 5 | 5 | 2 | 3 | 1 | 2 | 85 |
| `g06_SHTCA_vs_s4sks30` | 1 | 3 | 18 | 18 | 4 | 5 | 5 | 1 | 1 | 1 | 0 | 57 |
| **OVERALL** | **2** | **16** | **150** | **139** | **39** | **22** | **33** | **21** | **22** | **15** | **11** | **470** |
| **SHARE %** | **0%** | **3%** | **32%** | **30%** | **8%** | **5%** | **7%** | **4%** | **5%** | **3%** | **2%** | |

### Ground-Truth Agreement (`scripts/check_vs_chesscom.py`, `80` labeled moves)
- **Before Step 9D + 9E (after Step 9B):** `47 / 80 (58.8%)`
- **After Step 9D + 9E:** `58 / 80 (72.5%)` (+11 exact matches; `10 / 10` Great Move recall, false-positive Great Moves on Best reduced from `12` to `3`, and `Miss` recall improved from `7 / 14` to `11 / 14`).

