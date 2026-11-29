# ChessLab — Application Feature Documentation

**ChessLab** is an open-source-powered, self-hosted chess analysis web application built with **Flask**, **Python-Chess**, and the **Stockfish** UCI engine. It provides engine-backed game analysis, move classification, opening detection, game reviews, Chess.com game imports, and AI-driven coaching summaries.

---

## 1. System Architecture Overview

```mermaid
graph TD
    Client[Browser / Frontend Client]
    
    subgraph Frontend [Presentation Layer]
        BoardUI[ChessBoardUI & SVG Pieces]
        EvalChart[Chart.js Eval Graph]
        MoveList[Move List & Callouts]
        ChesscomUI[Chess.com Importer]
    end

    subgraph Backend [Flask Application Layer]
        AuthBP[Auth Blueprint - Flask-Login / CSRF]
        MainBP[Main Blueprint - Jinja Views]
        ApiBP[REST API Blueprint]
    end

    subgraph Services [Business & Chess Services]
        EngineSvc[EngineService - Persistent Stockfish UCI]
        AnalysisSvc[AnalysisService - Classification & Flags]
        OpeningSvc[OpeningService - ECO Reference Matcher]
        PgnSvc[PgnService - PGN / FEN Parser]
        ChesscomSvc[ChessComService - Public Data API]
        AiSvc[AiCommentaryService - Google Gemini]
    end

    subgraph Storage [Persistence Layer]
        SQLite[(SQLite Database - chess.db)]
    end

    Client --> Frontend
    Frontend -->|Fetch API / JSON| ApiBP
    Frontend -->|Page Navigation| MainBP
    Frontend -->|Login/Register| AuthBP
    
    ApiBP --> Services
    Services --> EngineSvc
    Services --> SQLite
    ChesscomSvc -->|HTTPS| ChesscomAPI[Chess.com Public API]
    AiSvc -->|SDK| GeminiAPI[Google Gemini AI Studio]
```

### Technology Stack Summary
- **Backend**: Python 3.12+, Flask, Flask-SQLAlchemy, Flask-Login, Flask-Migrate, Flask-WTF, Flask-Limiter.
- **Chess & Engine**: `python-chess` (backend logic), `chess.js` (frontend board rules), Stockfish 16+ (persistent UCI subprocess).
- **Frontend**: HTML5, Vanilla ES6 JavaScript, Bootstrap 5, FontAwesome 6, Chart.js.
- **Database**: SQLite (`chess.db`) storing users, games, moves, cached positions, engine evaluations, favorites, and user settings.
- **AI Integration**: Google Gemini API via `google-genai` SDK (deterministic metrics interpreted by LLM; free tier compatible).

---

## 2. Comprehensive Feature Breakdown

### 2.1 Interactive Chess Board & Workspace
- **Original Vector SVG Board & Pieces**:
  - Independent vector artwork with no proprietary chess platform assets.
  - **4 Piece Themes**: *Classic*, *Monochrome*, *Ocean*, *Forest*.
  - **5 Board Color Schemes**: *Classic Green*, *Walnut*, *Blue*, *Slate*, *Coral*.
- **Board Interaction & Mechanics**:
  - **Drag-and-Drop & Click-to-Move**: Intuitive input methods with client-side legal move validation (`chess.js`).
  - **Legal Move Dots**: Square indicators showing available destination squares.
  - **Last Move Highlight**: Visual square coloring showing the origin and destination of the most recent move.
  - **Board Orientation**: One-click flip button (`btnFlip`) to analyze from either White's or Black's perspective.
  - **Navigation Controls**:
    - `Go to Start` (`btnGoStart`)
    - `Previous Move` (`btnPrev` / Left arrow)
    - `Next Move` (`btnNext` / Right arrow)
    - `Go to End` (`btnGoEnd`)
    - `Undo` & `Redo` (`btnUndo`, `btnRedo`)
    - `Reset Board` (`btnReset`)
  - **Board Settings Panel**: In-place controls to toggle coordinates, switch themes, configure engine search depth (4–24), and enable/disable auto-analysis.

---

### 2.2 Persistent Stockfish Engine Integration
- **Long-Running Subprocess**:
  - Uses `python-chess.engine.SimpleEngine` with lazy initialization and persistent lifetime across requests.
  - Avoids subprocess spawning overhead on every request.
- **Multi-PV (Principal Variation)**:
  - Generates multiple candidate engine lines simultaneously (default: 3 lines).
  - Displays centipawn evaluation, mate-in-N scores, depth, thinking time, and algebraic move lines (`pv_san`).
- **Real-Time Evaluation Bar**:
  - Vertical dynamic bar alongside the board reflecting winning advantage.
  - Responsive visual percentage with a ±1000 centipawn clamp scale.
  - Shows exact numerical evaluation (`+1.45`, `-0.80`) or forced mate badges (`#3`, `#-2`).
- **Position Evaluation Caching**:
  - Database caching (`positions` and `analyses` tables) stores computed engine evaluations by FEN and depth to deliver instantaneous responses on re-visited lines.

---

### 2.3 Move Classification & Heuristic Analysis
Every move is compared against Stockfish's optimal line and categorized based on centipawn loss from the moving player's perspective:

| Classification | Notation / Glyph | Centipawn Loss Criteria / Condition | Color Indicator |
| :--- | :---: | :--- | :--- |
| **Brilliant / Great Move** | `!` / `!!` | Objectively best move with major tactical evaluation swing (swing $\ge$ 150 cp) | Teal / Blue (`#26c2a3` / `#5b9bd5`) |
| **Best** | `★` | Top engine move or 0 centipawn loss | Lime Green (`#8fce00`) |
| **Excellent** | `✓` | $\le 20$ centipawn loss | Light Green (`#a9d751`) |
| **Good** | `✓` | $\le 60$ centipawn loss | Yellow-Green (`#c9d94a`) |
| **Book Move** | `B` | First 10 plies within 30 centipawn loss | Khaki Brown (`#b58863`) |
| **Inaccuracy** | `?!` | $61$ to $120$ centipawn loss | Yellow / Amber (`#f5c542`) |
| **Mistake** | `?` | $121$ to $250$ centipawn loss | Orange (`#f28c28`) |
| **Blunder** | `??` | $> 250$ centipawn loss | Crimson Red (`#e03c3c`) |
| **Forced Move** | `F` | Only single legal move in the position | Neutral Gray (`#9e9e9e`) |

#### Dynamic Visual Callout & Engine Arrows
- Clicking any analyzed move reveals an interactive **Move Callout Card**:
  - Displays move number, classification badge, and evaluation.
  - **Dynamic Board Arrow**: Automatically draws a colored vector arrow showing the recommended engine alternative whenever a sub-optimal move was played.
  - Friendly suggestion banner: *"This could be a better move [Alternative]"*.

---

### 2.4 Opening Identification & ECO Library
- Bundled database (`app/static/data/eco.json`) containing standard Encyclopedia of Chess Openings (ECO) codes.
- Matches positions dynamically via UCI move sequences or FEN strings.
- Displays:
  - **ECO Code** (e.g., `B07`, `C50`, `E60`).
  - **Opening Name** (e.g., *King's Pawn Game*, *Ruy Lopez*, *Sicilian Defense*).
  - **Variation Name** (e.g., *Open, Dragon Variation*, *Morphy Defense*).

---

### 2.5 Game Review & Batch Analysis
- **Full Sequential or Batch Review**:
  - Automatically iterates through every half-move of a loaded game.
  - Evaluates position transitions before and after each move.
  - Assigns move classifications and records evaluation trends across all plies.
  - Displays real-time progress bar with live ply count.

---

### 2.6 Dynamic Evaluation Graph (Chart.js)
- Responsive line chart showing the balance of advantage across the game.
- **X-axis**: Move ply numbers ($0, 1, 2, \dots, N$).
- **Y-axis**: Advantage in pawns (positive for White, negative for Black; forced mates mapped to maximum bounds).
- Real-time updates as moves are entered on the board or batch-reviewed.

---

### 2.7 Chess.com Integration
- **Public Data API Connectivity**:
  - Queries `https://api.chess.com/pub/` with no user credentials or web scraping required.
- **Player Profile Lookup**: Retrieves avatar, member since, title, follower count, and public statistics.
- **Recent Games Browser**:
  - Automatically walks the player's monthly archives.
  - Lists the 10 most recent games across all time controls (Rapid, Blitz, Bullet, Daily).
  - Displays game date, ratings, and outcome badge (*Won*, *Lost*, *Drew*).
- **One-Click Import & Review**:
  - Directly loads the game's PGN onto the analysis board.
  - Automatically identifies whether the user played White or Black.
  - Launches a full Stockfish Game Review.

---

### 2.8 AI Coaching Suite (Powered by Google Gemini)
> [!NOTE]
> Designed for accuracy and hallucination prevention: The Gemini LLM is never asked to calculate chess lines or judge positions on its own. It acts purely as a narrator and coach over deterministic Stockfish data.

1. **AI Live Position Suggestion (`/api/ai/suggest_move`)**:
   - In live board analysis, provides an encouraging, natural conversational tip for the side to move (e.g., *"How about trying Re4 here to seize the open file?"*).
2. **AI Move Coach Insight (`/api/ai/comment_move`)**:
   - Available on any move chip in the callout card.
   - Provides a concise 2–3 sentence explanation of the tactical or positional idea behind the move and why the engine preferred an alternative.
3. **AI Single Game Summary (`/api/ai/summarize_game`)**:
   - Post-game narrative reviewing performance across opening, middlegame, and endgame.
   - Highlights worst moments and key turning points with concrete advice for next games.
4. **AI Cross-Game Pattern Summary (`/api/ai/pattern_summary`)**:
   - Dashboard-level insight aggregating classification statistics across the user's saved games.
   - Detects recurring weaknesses (e.g., *"Your blunders cluster predominantly in the middlegame (move 20–40) when transitioning from the opening"*).

---

### 2.9 User Accounts, Dashboard & Persistence
- **Authentication System**:
  - User registration, login, logout, and session cookies with "Remember Me" support.
  - Werkzeug password hashing and Flask-WTF CSRF validation.
  - IP-based rate limiting on sensitive routes.
- **User Dashboard**:
  - Summary of saved games and total game counter.
  - Quick action to launch new analysis.
  - Table of recent analyses with opening details, player names, and timestamps.
  - One-click deletion of saved games.
- **Game Persistence & Export**:
  - Save interactive games with all custom titles, notes, moves, evaluations, classifications, and owner perspective.
  - Export saved games directly to standard PGN string copied to clipboard.
- **Position Bookmarks / Favorites**:
  - Bookmark arbitrary FEN positions or specific game positions with custom labels and notes.
  - One-click loading from the dashboard into the analysis board.
- **Persistent Preferences**:
  - Dark/Light mode theme.
  - Default board theme and piece set.
  - Default engine search depth and multi-PV settings.
  - Coordinate labels and auto-analysis toggles.

---

## 3. REST API Reference

All responses conform to the standard envelope format:
- Success: `{"success": true, "data": { ... }, "message": "..."}`
- Error: `{"success": false, "error": "Error description"}`

| Method | Endpoint | Description | Auth Required | Rate Limit |
| :--- | :--- | :--- | :---: | :--- |
| `POST` | `/api/analyze` | Run Stockfish analysis on a FEN string | No | 60/min |
| `POST` | `/api/analyze_move` | Analyze single move (before/after evaluation & classification) | No | 600/min |
| `POST` | `/api/analyze_game_batch` | Batch analyze an array of moves for Game Review | No | 60/min |
| `GET` | `/api/legal_moves` | Return list of legal UCI moves for a given FEN | No | Standard |
| `GET` | `/api/engine_status` | Return engine subprocess liveness status | No | Standard |
| `POST` | `/api/load_pgn` | Parse PGN text into headers, move list, and opening | No | 30/min |
| `POST` | `/api/load_fen` | Validate/normalize FEN, return material and state flags | No | Standard |
| `GET` | `/api/chesscom/profile/<user>` | Fetch public profile from Chess.com | No | 30/min |
| `GET` | `/api/chesscom/games/<user>` | Fetch recent public games (with PGN) from Chess.com | No | 15/min |
| `POST` | `/api/ai/suggest_move` | Get conversational one-sentence suggestion for live FEN | Yes | 60/hour |
| `POST` | `/api/ai/comment_move` | Get AI coaching explanation on an individual move | Yes | 60/hour |
| `POST` | `/api/ai/summarize_game` | Get 3–5 paragraph natural language recap of reviewed game | Yes | 10/hour |
| `GET` | `/api/ai/pattern_summary` | Get cross-game pattern insight across saved games | Yes | 10/hour |
| `POST` | `/api/save_game` | Persist or update a game with move analyses | Yes | 30/min |
| `GET` | `/api/game/<id>` | Fetch a saved game with moves and evaluations | Yes | Standard |
| `DELETE`| `/api/game/<id>` | Delete a saved game | Yes | Standard |
| `GET` | `/api/export_pgn/<id>` | Export saved game as standard PGN string | Yes | Standard |
| `GET` | `/api/history` | Get paginated list of current user's saved games | Yes | Standard |
| `POST` | `/api/favorites` | Bookmark a position (FEN) or game | Yes | Standard |
| `DELETE`| `/api/favorites/<id>` | Delete a bookmarked favorite | Yes | Standard |
| `GET` | `/api/profile` | Get user account info and saved preferences | Yes | Standard |
| `PUT` | `/api/profile` | Update user settings (theme, piece set, engine depth) | Yes | Standard |
