# ChessLab — Chess Analysis Web Application

ChessLab is an original, open-source-powered chess analysis workspace built with Flask and
Stockfish. It lets you import a PGN game or FEN position, get real-time engine evaluation with
multiple principal variations, automatic move classification (Best, Blunder, Brilliant, ...),
opening detection, and an evaluation graph — all in a self-hosted web app.

This project does not use or copy any proprietary code, branding, logos, or visual assets from
any commercial chess platform. The board is rendered with original vector piece artwork, and all
chess logic runs on the open-source `python-chess` (backend) and `chess.js` (frontend) libraries
plus the Stockfish engine.

---

## Features

- **Authentication** — registration, login/logout, "remember me", hashed passwords, CSRF-protected forms.
- **Interactive board** — drag & drop, click-to-move, legal move highlighting, last-move highlighting,
  flip, undo/redo, reset, coordinates, multiple board and piece color themes.
- **PGN / FEN support** — import a PGN, export a saved game back to PGN, load/validate a FEN,
  copy the current FEN to your clipboard.
- **Persistent Stockfish engine** — a single long-running engine process (via `python-chess.engine`)
  serves best move, centipawn/mate score, depth, nodes, thinking time, and multiple principal variations.
- **Auto-analysis** — every move you play is sent to the backend and classified automatically.
- **Chess.com game import & Game Review** — enter any public Chess.com username to pull their
  most recent games (via Chess.com's official public data API) and run a full sequential
  Stockfish review: every move is classified, and whenever a played move wasn't the engine's top
  choice, the board draws an arrow to the recommended alternative with a "you missed X" callout —
  similar in spirit to the game-review feature on popular chess sites.
- **Move classification** — Best, Excellent, Good, Inaccuracy, Mistake, Blunder, Great Move,
  Book Move, Forced Move, based on centipawn loss versus the engine's top choice.
- **Opening detection** — ECO code, opening name, and variation, matched against a bundled
  reference database as moves are played.
- **Evaluation bar and graph** — a live vertical evaluation bar plus a Chart.js line graph of the
  evaluation across the whole game.
- **AI coaching (optional)** — powered by Google's Gemini API (free tier via Google AI Studio,
  no billing setup required). Two features, both built so the LLM
  only narrates statistics that Stockfish already computed (it never judges a position itself):
  - *AI Game Summary* — a plain-language recap of one reviewed game (analysis board).
  - *AI Coaching Insights* — a cross-game pattern summary on the dashboard, aggregating
    classification/phase statistics across your saved, reviewed games to surface recurring
    weaknesses (e.g. "you blunder most often in the middlegame"). Requires a `GEMINI_API_KEY`;
    the app runs perfectly well without one, with these two features simply disabled.
- **Dashboard** — saved games, favorite positions, and account settings.
- **Dark / light themes**, responsive Bootstrap 5 layout.
- **REST API** — `/api/analyze`, `/api/analyze_move`, `/api/load_pgn`, `/api/load_fen`,
  `/api/save_game`, `/api/game/<id>`, `/api/history`, `/api/profile`, `/api/favorites`, and more.
- **Rate limiting** (Flask-Limiter), CSRF protection (Flask-WTF), and structured logging
  (application, engine, and request logs) out of the box.

---

## Tech Stack

| Layer      | Technology |
|------------|------------|
| Backend    | Python 3.12+, Flask, Flask-SQLAlchemy, Flask-Login, Flask-Migrate, Flask-WTF, Flask-Limiter |
| Database   | SQLite (`chess.db`) |
| Chess      | `python-chess` (backend), `chess.js` (frontend), Stockfish (UCI engine) |
| Frontend   | HTML5, CSS3, Bootstrap 5, vanilla ES6, Fetch API, Chart.js |

---

## Project Structure

```
chess_analysis_app/
├── app/
│   ├── __init__.py             # Application factory
│   ├── extensions.py           # Shared Flask extension instances
│   ├── models.py               # SQLAlchemy models (Users, Games, Moves, Positions, Analysis, Favorites, Settings)
│   ├── auth/                   # Auth blueprint (register, login, logout)
│   │   ├── __init__.py
│   │   ├── forms.py
│   │   └── routes.py
│   ├── main/                   # Page routes (landing, dashboard, analysis board)
│   │   ├── __init__.py
│   │   └── routes.py
│   ├── api/                    # REST API blueprint
│   │   ├── __init__.py
│   │   └── routes.py
│   ├── services/                # Business logic, separated from routes
│   │   ├── engine_service.py    # Persistent Stockfish process wrapper
│   │   ├── analysis_service.py  # Move classification, material, position flags
│   │   ├── opening_service.py   # ECO opening detection
│   │   └── pgn_service.py       # PGN/FEN parsing & export
│   ├── utils/
│   │   ├── helpers.py           # JSON envelope helpers, error-handling decorator
│   │   ├── chess_utils.py       # Legal moves, FEN validation, piece maps
│   │   └── eval_utils.py        # Evaluation formatting, eval-bar math
│   ├── templates/                # Jinja templates (Bootstrap 5)
│   └── static/
│       ├── css/                  # style.css, themes.css
│       ├── js/                   # board.js, pieces.js, engine.js, analysis.js, theme.js, main.js
│       └── data/eco.json         # Bundled ECO opening reference database
├── migrations/                   # Flask-Migrate / Alembic migration scripts
├── tests/                        # Pytest suite (auth + API)
├── config.py                     # Environment-driven configuration
├── run.py                        # Application entry point
├── requirements.txt
└── .env.example
```

---

## Requirements

- Python 3.12 or newer
- Stockfish engine binary (see installation instructions below)
- pip

---

## Installation & Setup

### 1. Clone / unpack the project and create a virtual environment

```bash
cd chess_analysis_app
python3 -m venv venv
source venv/bin/activate        # On Windows: venv\Scripts\activate
```

### 2. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 3. Install Stockfish

**Debian / Ubuntu:**
```bash
sudo apt-get update
sudo apt-get install -y stockfish
# Binary is typically installed at /usr/games/stockfish
```

**macOS (Homebrew):**
```bash
brew install stockfish
# Binary is typically installed at /opt/homebrew/bin/stockfish (Apple Silicon)
# or /usr/local/bin/stockfish (Intel)
```

**Windows:**
Download a release from the official Stockfish website (https://stockfishchess.org/download/)
and note the path to `stockfish.exe`.

### 4. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` and set `STOCKFISH_PATH` to the actual path of your Stockfish binary, and set a
strong random `SECRET_KEY` for production use. The app also auto-detects common install
locations (`/usr/games/stockfish`, `/usr/bin/stockfish`, etc.) if `STOCKFISH_PATH` is left as-is.

**Optional: enable AI coaching.** To turn on the *AI Game Summary* and *AI Coaching Insights*
features, get a **free** API key from Google AI Studio (https://aistudio.google.com/apikey — no
billing account required) and set it in `.env`:

```
GEMINI_API_KEY=AIza...
```

Leaving this blank is completely fine — the rest of the app (Stockfish analysis, PGN/FEN,
Chess.com import, Game Review, move classification) works fully without it; the two AI panels
will simply show a clear "not configured" message instead of a summary.

### 5. Initialize the SQLite database

If this is the first time setting up the project:

```bash
export FLASK_APP=run.py          # On Windows (cmd): set FLASK_APP=run.py
flask db init
flask db migrate -m "Initial migration"
flask db upgrade
```

This creates `chess.db` with all required tables: `users`, `games`, `moves`, `positions`,
`analyses`, `favorites`, and `settings`.

If the `migrations/` folder already exists (e.g. you pulled this repository as-is), just run:

```bash
flask db upgrade
```

### 6. Run the development server

```bash
python run.py
```

or

```bash
flask run
```

The app will be available at **http://127.0.0.1:5000**.

### 7. Log in to the application

1. Open http://127.0.0.1:5000 in your browser.
2. Click **Sign Up** and create an account (username, email, password).
3. Log in with your new credentials.
4. Open the **Analysis Board** from the navigation bar, or from your **Dashboard**.

You can also use the Analysis Board without an account — engine analysis, PGN/FEN loading are
available to anonymous visitors. Saving games and favorites requires an account.

---

## Running Tests

```bash
pip install pytest
pytest tests/ -v
```

The test suite covers authentication flows (registration, login, logout) and the REST API
(engine analysis, move classification, PGN/FEN parsing, game persistence, and profile endpoints).
Tests use an in-memory SQLite database and a reduced Stockfish search depth for speed.

---

## Running in Production

Use a production WSGI server instead of the Flask development server:

```bash
pip install gunicorn
export FLASK_CONFIG=production
export SECRET_KEY="<a long random string>"
gunicorn -w 2 -b 0.0.0.0:8000 "run:app"
```

Notes for production deployments:

- Set `SESSION_COOKIE_SECURE` (enabled automatically under `ProductionConfig`) and serve the
  app over HTTPS, or logins will fail silently because the secure cookie won't be sent over plain HTTP.
- Consider a persistent rate-limiter backend (e.g. Redis) via `RATELIMIT_STORAGE_URI` instead of
  the default in-memory store, especially if you run multiple worker processes.
- The Stockfish engine process is started lazily on first use and persists for the lifetime of
  each worker process; with multiple Gunicorn workers, each worker maintains its own engine.

---

## API Reference (summary)

| Method | Endpoint                    | Description                                         | Auth required |
|--------|------------------------------|------------------------------------------------------|---------------|
| POST   | `/api/analyze`               | Analyze a FEN position with Stockfish                | No |
| POST   | `/api/analyze_move`          | Analyze & classify a single played move              | No |
| GET    | `/api/legal_moves?fen=...`   | List legal moves for a position                      | No |
| GET    | `/api/engine_status`         | Whether the Stockfish process is running              | No |
| POST   | `/api/load_pgn`               | Parse a PGN into headers + move list + opening        | No |
| POST   | `/api/load_fen`               | Validate/normalize a FEN + position info              | No |
| GET    | `/api/chesscom/profile/<username>` | Public Chess.com profile info                     | No |
| GET    | `/api/chesscom/games/<username>`   | Recent public games (PGN included) from Chess.com | No |
| POST   | `/api/ai/summarize_game`      | Plain-language recap of one reviewed game (needs `GEMINI_API_KEY`) | Yes |
| GET    | `/api/ai/pattern_summary`     | Cross-game weakness/pattern summary (needs `GEMINI_API_KEY`)       | Yes |
| POST   | `/api/save_game`              | Save (or update) a game for the current user          | Yes |
| GET    | `/api/game/<id>`               | Fetch a saved game and its moves                      | Yes |
| DELETE | `/api/game/<id>`               | Delete a saved game                                   | Yes |
| GET    | `/api/export_pgn/<id>`        | Export a saved game as PGN text                       | Yes |
| GET    | `/api/history`                | Paginated list of the user's saved games              | Yes |
| POST   | `/api/favorites`              | Bookmark a position or game                           | Yes |
| DELETE | `/api/favorites/<id>`         | Remove a favorite                                     | Yes |
| GET    | `/api/profile`                | Current user's profile & settings                     | Yes |
| PUT    | `/api/profile`                | Update user settings (theme, board style, engine depth, ...) | Yes |

All API responses use the envelope `{"success": true/false, "data": {...}}` or
`{"success": false, "error": "message"}`.

---

## Screenshots

_Add screenshots of the landing page, analysis board, and dashboard here once you have run the
application locally, e.g.:_

- `docs/screenshots/landing.png`
- `docs/screenshots/analysis-board.png`
- `docs/screenshots/dashboard.png`

---

## License & Attribution

This is an original application. It uses the following open-source libraries under their
respective licenses: Flask and its extensions (BSD), `python-chess` (GPL v3), `chess.js` (BSD),
Stockfish (GPL v3), Bootstrap 5 (MIT), Chart.js (MIT), Font Awesome (Font Awesome Free License),
the `requests` HTTP library (Apache 2.0), and the `google-genai` SDK (Apache 2.0). No proprietary
code, UI, or assets from any commercial chess platform are included. The optional Chess.com import
feature reads only publicly exposed data through Chess.com's official, documented,
no-authentication-required public data API (see
https://www.chess.com/news/view/published-data-api) and does not access, store, or transmit any
Chess.com account credentials. The optional AI coaching feature sends only already-computed,
anonymized move statistics (classifications, evaluations, game phase) to Google's Gemini API —
never raw account credentials, and no chess judgment is delegated to the LLM itself.
