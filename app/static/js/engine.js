/**
 * Thin fetch-based client for the backend REST API (/api/...).
 * Centralizes CSRF header injection and JSON error handling.
 */

const ChessAPI = {
    _csrfToken() {
        const meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.getAttribute("content") : "";
    },

    async _request(method, url, body) {
        const headers = { "Content-Type": "application/json" };
        if (method !== "GET") {
            headers["X-CSRFToken"] = this._csrfToken();
        }
        const response = await fetch(url, {
            method,
            headers,
            body: body !== undefined ? JSON.stringify(body) : undefined,
        });

        if (response.redirected && response.url.includes("/login")) {
            throw new Error("Authentication required. Please log in to use this feature.");
        }

        const contentType = response.headers.get("content-type") || "";
        let data;

        if (!contentType.includes("application/json")) {
            const rawText = await response.text();
            if (rawText.includes("<!DOCTYPE html>") || rawText.includes("<html")) {
                throw new Error("Server returned an HTML page instead of JSON. You may need to log in or reload the page.");
            }
            throw new Error(`Server returned a non-JSON response (HTTP ${response.status}).`);
        }

        try {
            data = await response.json();
        } catch (err) {
            throw new Error(`Server response could not be parsed as JSON (HTTP ${response.status}).`);
        }

        if (!response.ok || data.success === false) {
            throw new Error(data.error || `Request failed with status ${response.status}`);
        }
        return data.data !== undefined ? data.data : data;
    },

    analyze(fen, depth, multipv) {
        return this._request("POST", "/api/analyze", { fen, depth, multipv });
    },

    analyzeMove(fenBefore, moveUci, depth, options = {}) {
        const body = { fen_before: fenBefore, move_uci: moveUci, depth };
        if (options.prev_opp_delta_w !== undefined && options.prev_opp_delta_w !== null) {
            body.prev_opp_delta_w = options.prev_opp_delta_w;
        }
        if (options.allow_book !== undefined) {
            body.allow_book = options.allow_book;
        }
        return this._request("POST", "/api/analyze_move", body);
    },

    analyzeGameBatch(moves, depth) {
        return this._request("POST", "/api/analyze_game_batch", { moves, depth });
    },


    legalMoves(fen) {
        return this._request("GET", `/api/legal_moves?fen=${encodeURIComponent(fen)}`);
    },

    loadPgn(pgn) {
        return this._request("POST", "/api/load_pgn", { pgn });
    },

    loadFen(fen) {
        return this._request("POST", "/api/load_fen", { fen });
    },

    saveGame(payload) {
        return this._request("POST", "/api/save_game", payload);
    },

    getGame(gameId) {
        return this._request("GET", `/api/game/${gameId}`);
    },

    deleteGame(gameId) {
        return this._request("DELETE", `/api/game/${gameId}`);
    },

    exportPgn(gameId) {
        return this._request("GET", `/api/export_pgn/${gameId}`);
    },

    history(page = 1, perPage = 20) {
        return this._request("GET", `/api/history?page=${page}&per_page=${perPage}`);
    },

    addFavorite(payload) {
        return this._request("POST", "/api/favorites", payload);
    },

    removeFavorite(favoriteId) {
        return this._request("DELETE", `/api/favorites/${favoriteId}`);
    },

    profile() {
        return this._request("GET", "/api/profile");
    },

    updateProfile(payload) {
        return this._request("PUT", "/api/profile", payload);
    },

    engineStatus() {
        return this._request("GET", "/api/engine_status");
    },

    chesscomProfile(username) {
        return this._request("GET", `/api/chesscom/profile/${encodeURIComponent(username)}`);
    },

    chesscomGames(username, limit = 10) {
        return this._request("GET", `/api/chesscom/games/${encodeURIComponent(username)}?limit=${limit}`);
    },

    syncChesscom(payload = {}) {
        return this._request("POST", "/api/chesscom/sync", payload);
    },

    getChesscomStats() {
        return this._request("GET", "/api/chesscom/stats");
    },

    updateChesscomUsername(username) {
        return this._request("PUT", "/api/chesscom/username", { username });
    },

    aiCommentMove(payload) {
        return this._request("POST", "/api/ai/comment_move", payload);
    },

    aiSuggestMove(payload) {
        return this._request("POST", "/api/ai/suggest_move", payload);
    },

    aiSummarizeGame(payload) {
        return this._request("POST", "/api/ai/summarize_game", payload);
    },

    aiPatternSummary(limit = 15) {
        return this._request("GET", `/api/ai/pattern_summary?limit=${limit}`);
    },

    getPerformanceReport(gameId) {
        return this._request("GET", `/api/game/${gameId}/performance_report`);
    },

    runGameReview(gameId, depth = 12) {
        return this._request("POST", `/api/game/${gameId}/run_review`, { depth });
    },

    analyzeRecentChesscom(limit = 5, depth = 10) {
        return this._request("POST", "/api/chesscom/analyze_recent", { limit, depth });
    },

    analyzeGameReport(payload) {
        return this._request("POST", "/api/analyze_game_report", payload);
    },

    getDashboardStats(params = {}) {
        const qs = new URLSearchParams(params).toString();
        return this._request("GET", `/api/dashboard/stats${qs ? `?${qs}` : ""}`);
    },

    autoCoachGame(payload) {
        return this._request("POST", "/api/ai/auto_coach_game", payload);
    },

    explainBlunder(payload) {
        return this._request("POST", "/api/blunder_explanation", payload);
    },
};

/**
 * Determine the winner of a checkmate position from the FEN AFTER the mating move.
 * The side to move in that FEN is the mated side, so the winner is the opposite color.
 * Returns "white", "black", or null if the FEN cannot be parsed.
 */
function checkmateWinnerFromFen(fen) {
    if (!fen || typeof fen !== "string") return null;
    const parts = fen.trim().split(/\s+/);
    if (parts.length < 2) return null;
    const activeColor = parts[1].toLowerCase();
    if (activeColor === "b") return "white";
    if (activeColor === "w") return "black";
    return null;
}

/**
 * Determine whether a move record was played by White using explicit side,
 * fenBefore's active color, or plyNumber parity as last-resort fallback.
 */
function isWhiteMoveFromRecord(record) {
    if (!record) return true;
    const side = record.side || record.color;
    if (typeof side === "string") {
        const s = side.trim().toLowerCase();
        if (s === "w" || s === "white") return true;
        if (s === "b" || s === "black") return false;
    }
    const fen = record.fenBefore || record.fen_before;
    if (typeof fen === "string" && fen.trim()) {
        const parts = fen.trim().split(/\s+/);
        if (parts.length >= 2) {
            if (parts[1].toLowerCase() === "w") return true;
            if (parts[1].toLowerCase() === "b") return false;
        }
    }
    const ply = record.plyNumber !== undefined ? record.plyNumber : record.ply_number;
    return typeof ply === "number" ? (ply % 2 === 1) : true;
}

/**
 * Derive { plyNumber, moveNumber, isWhite } from a FEN before a move is played.
 */
function moveMetaFromFen(fen) {
    if (typeof fen === "string" && fen.trim()) {
        const parts = fen.trim().split(/\s+/);
        if (parts.length >= 2) {
            const isWhite = parts[1].toLowerCase() !== "b";
            const parsedFullmove = parts.length >= 6 ? parseInt(parts[5], 10) : 1;
            const moveNumber = Number.isFinite(parsedFullmove) && parsedFullmove >= 1 ? parsedFullmove : 1;
            const plyNumber = 2 * (moveNumber - 1) + (isWhite ? 1 : 2);
            return { plyNumber, moveNumber, isWhite };
        }
    }
    return { plyNumber: 1, moveNumber: 1, isWhite: true };
}

