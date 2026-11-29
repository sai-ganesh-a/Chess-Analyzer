/**
 * Chess.com import panel.
 *
 * Lets a visitor type in a Chess.com username, fetches that player's most
 * recent public games via the backend (/api/chesscom/games/<username>,
 * which in turn calls Chess.com's official public data API), and loads a
 * selected game onto the analysis board for a full Stockfish game review.
 */

(function () {
    let lastFetchedGames = [];

    const els = {};

    function bindEls() {
        els.usernameInput = document.getElementById("chesscomUsernameInput");
        els.fetchBtn = document.getElementById("btnFetchChesscomGames");
        els.status = document.getElementById("chesscomStatus");
        els.gamesList = document.getElementById("chesscomGamesList");
    }

    function init() {
        bindEls();
        if (!els.fetchBtn) return; // panel not present on this page

        els.fetchBtn.addEventListener("click", fetchGames);
        els.usernameInput.addEventListener("keydown", (e) => {
            if (e.key === "Enter") fetchGames();
        });
    }

    async function fetchGames() {
        const username = els.usernameInput.value.trim();
        if (!username) return;

        setStatus("Fetching recent games from Chess.com...", "text-muted");
        els.gamesList.innerHTML = "";
        els.fetchBtn.disabled = true;

        try {
            const result = await ChessAPI.chesscomGames(username, 10);
            lastFetchedGames = result.games;
            if (!lastFetchedGames.length) {
                setStatus("No public games found for this player.", "text-warning");
                return;
            }
            renderGamesList(lastFetchedGames, result.username);
            setStatus(`Found ${lastFetchedGames.length} recent game(s) for "${result.username}".`, "text-success");
        } catch (err) {
            setStatus(err.message, "text-danger");
        } finally {
            els.fetchBtn.disabled = false;
        }
    }

    function renderGamesList(games, username) {
        els.gamesList.innerHTML = "";
        games.forEach((game, index) => {
            const opponentSide = game.perspective_side === "white" ? "black" : "white";
            const opponent = game[opponentSide]?.username || "Unknown";
            const ownRating = game[game.perspective_side]?.rating;
            const opponentRating = game[opponentSide]?.rating;
            const date = game.end_time ? new Date(game.end_time * 1000).toLocaleDateString() : "Unknown date";

            const row = document.createElement("div");
            row.className = "d-flex justify-content-between align-items-center py-2 border-bottom chesscom-game-row";

            const outcomeBadgeClass = {
                Won: "bg-success", Lost: "bg-danger", Drew: "bg-secondary", Unknown: "bg-secondary",
            }[game.outcome_summary] || "bg-secondary";

            row.innerHTML = `
                <div>
                    <div class="fw-semibold">
                        vs ${escapeHtml(opponent)} ${opponentRating ? `(${opponentRating})` : ""}
                        <span class="badge ${outcomeBadgeClass} ms-1">${game.outcome_summary}</span>
                    </div>
                    <div class="text-muted small">
                        ${escapeHtml(game.time_class)} &middot; ${date}
                        ${ownRating ? `&middot; your rating: ${ownRating}` : ""}
                    </div>
                </div>
                <button class="btn btn-sm btn-primary btn-analyze-chesscom-game d-inline-flex align-items-center" data-index="${index}">
                    <i data-lucide="chart-no-axes-combined" class="me-1"></i>Analyze
                </button>
            `;
            els.gamesList.appendChild(row);
        });
        if (window.refreshLucideIcons) window.refreshLucideIcons();

        els.gamesList.querySelectorAll(".btn-analyze-chesscom-game").forEach((btn) => {
            btn.addEventListener("click", async () => {
                const index = parseInt(btn.dataset.index, 10);
                await analyzeSelectedGame(lastFetchedGames[index], btn);
            });
        });
    }

    async function analyzeSelectedGame(game, buttonEl) {
        if (!window.ChessLabAnalysis) {
            setStatus("Analysis board is not ready yet. Please reload the page.", "text-danger");
            return;
        }
        if (!game.pgn) {
            setStatus("This game has no PGN data available.", "text-danger");
            return;
        }

        buttonEl.disabled = true;
        const originalText = buttonEl.innerHTML;
        buttonEl.innerHTML = '<i data-lucide="loader-2" class="lucide-spin me-1"></i>Loading...';
        if (window.refreshLucideIcons) window.refreshLucideIcons();

        try {
            await window.ChessLabAnalysis.loadGameFromPgn(game.pgn);

            const sideSelect = document.getElementById("playerSideSelect");
            if (sideSelect && game.perspective_side) {
                sideSelect.value = game.perspective_side;
            }

            setStatus("Game loaded. Running full Stockfish game review...", "text-muted");
            // Scroll the board into view so the user sees the game load.
            document.getElementById("chessBoard")?.scrollIntoView({ behavior: "smooth", block: "center" });
            await window.ChessLabAnalysis.runGameReview();
            setStatus("Game review complete! Click any move to see the engine's alternative.", "text-success");
        } catch (err) {
            setStatus(err.message, "text-danger");
        } finally {
            buttonEl.disabled = false;
            buttonEl.innerHTML = originalText;
        }
    }

    function setStatus(message, cssClass) {
        if (!els.status) return;
        els.status.textContent = message;
        els.status.className = `small ${cssClass}`;
    }

    function escapeHtml(str) {
        const div = document.createElement("div");
        div.textContent = str == null ? "" : String(str);
        return div.innerHTML;
    }

    document.addEventListener("DOMContentLoaded", init);
})();
