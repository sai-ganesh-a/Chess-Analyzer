/**
 * ChessBoardUI
 * ============
 * High-performance interactive chessboard adapter powered by Chessground (Lichess).
 *
 * CRITICAL ARCHITECTURAL CONTRACT:
 * - Chessground provides the hardware-accelerated interactive view layer (drag & drop,
 *   click-to-move, animations, arrow overlays, legal destination dots).
 * - chess.js remains the authoritative rules engine (move validation, check,
 *   checkmate, stalemate, castling, en passant, promotion, FEN and PGN generation).
 * - All existing public and internal contracts used by analysis.js, chesscom.js,
 *   and UI controls are strictly preserved.
 */

class ChessBoardUI {
    constructor(containerId, options = {}) {
        this.container = typeof containerId === "string" ? document.getElementById(containerId) : containerId;
        this.chess = new Chess();
        this.flipped = false;
        this.selectedSquare = null;
        this.lastMove = null;
        this.boardTheme = options.boardTheme || "walnut";
        this.pieceTheme = options.pieceTheme || "classic";
        this.showCoordinates = options.showCoordinates !== false;
        this.showLegalMoves = options.showLegalMoves !== false;
        this.onMove = options.onMove || (() => {});
        this.onPositionChange = options.onPositionChange || (() => {});
        this.history = []; // Array of FEN strings for history navigation
        this.historyIndex = -1;
        this.viewOnly = options.viewOnly || false;
        this.arrows = []; // [{ from, to, color }]
        this.customHighlights = {}; // { 'e4': 'blunder-square-played', ... }
        this.cg = null;

        if (options.fen) {
            this.chess.load(options.fen);
        }
        this._pushHistory();
        this._initChessground();
    }

    // ---------------------------------------------------------------
    // Chessground Lifecycle & Synchronization
    // ---------------------------------------------------------------

    _initChessground() {
        if (!this.container) return;
        this.container.innerHTML = "";
        this.container.dataset.boardTheme = this.boardTheme;
        this.container.dataset.pieceTheme = this.pieceTheme;

        const dests = this._calcDests();
        const inCheck = this._calcCheck();

        const config = {
            fen: this.chess.fen(),
            orientation: this.flipped ? "black" : "white",
            turnColor: this.chess.turn() === "w" ? "white" : "black",
            coordinates: this.showCoordinates,
            autoCastle: true,
            viewOnly: this.viewOnly,
            highlight: {
                lastMove: true,
                check: true,
                custom: this._buildCustomHighlightMap()
            },
            animation: {
                enabled: true,
                duration: 90
            },
            movable: {
                free: false, // Strict chess.js destination enforcement
                color: this.viewOnly ? undefined : (this.chess.turn() === "w" ? "white" : "black"),
                dests: dests,
                showDests: this.showLegalMoves,
                events: {
                    after: (orig, dest, metadata) => {
                        this._handleCgMove(orig, dest, metadata);
                    }
                }
            },
            drawable: {
                enabled: true,
                visible: true,
                autoShapes: this._buildAutoShapes(),
                brushes: {
                    green: { key: "g", color: "#22c55e", opacity: 0.85, lineWidth: 8 },
                    blue: { key: "b", color: "#38bdf8", opacity: 0.85, lineWidth: 8 },
                    red: { key: "r", color: "#ef4444", opacity: 0.85, lineWidth: 8 },
                    yellow: { key: "y", color: "#eab308", opacity: 0.85, lineWidth: 8 },
                    engineBest: { key: "eb", color: "#22c55e", opacity: 0.9, lineWidth: 9 },
                    engineAlt: { key: "ea", color: "#38bdf8", opacity: 0.85, lineWidth: 8 }
                }
            },
            events: {
                select: (key) => {
                    this.selectedSquare = key;
                }
            }
        };

        if (typeof Chessground === "function") {
            this.cg = Chessground(this.container, config);
        } else if (window.Chessground && typeof window.Chessground.Chessground === "function") {
            this.cg = window.Chessground.Chessground(this.container, config);
        } else if (window.Chessground && typeof window.Chessground === "function") {
            this.cg = window.Chessground(this.container, config);
        } else {
            console.error("Chessground library not found. Make sure chessground.min.js is loaded.");
        }
    }

    /**
     * Compute authoritative legal destinations directly from chess.js.
     * Returns a Map<Square, Square[]> that Chessground uses to restrict legal interaction.
     */
    _calcDests() {
        const dests = new Map();
        if (this.viewOnly) return dests;
        const moves = this.chess.moves({ verbose: true });
        for (const move of moves) {
            if (!dests.has(move.from)) {
                dests.set(move.from, []);
            }
            dests.get(move.from).push(move.to);
        }
        return dests;
    }

    _calcCheck() {
        const isCheck = (this.chess.inCheck ? this.chess.inCheck() : this.chess.in_check());
        if (isCheck) {
            return this.chess.turn() === "w" ? "white" : "black";
        }
        return false;
    }

    _buildCustomHighlightMap() {
        const map = new Map();
        if (this.customHighlights) {
            for (const [square, cls] of Object.entries(this.customHighlights)) {
                if (cls) map.set(square, cls);
            }
        }
        return map;
    }

    _buildAutoShapes() {
        if (!this.arrows || this.arrows.length === 0) return [];
        return this.arrows.map(a => {
            let brush = "green";
            if (a.color) {
                const c = a.color.toLowerCase();
                if (c.includes("ef4444") || c.includes("dc3545") || c.includes("red")) {
                    brush = "red";
                } else if (c.includes("38bdf8") || c.includes("0d6efd") || c.includes("blue")) {
                    brush = "blue";
                } else if (c.includes("eab308") || c.includes("ffc107") || c.includes("yellow")) {
                    brush = "yellow";
                } else {
                    brush = "green";
                }
            }
            return {
                orig: a.from,
                dest: a.to,
                brush: brush
            };
        });
    }

    /**
     * Push authoritative chess.js state down to Chessground view.
     * @param {boolean} animated Whether to smoothly animate piece transitions (snapped to 0 for rapid/jump nav)
     */
    _syncFromChess(animated = true) {
        if (!this.cg) return;

        if (this.container) {
            this.container.dataset.boardTheme = this.boardTheme;
            this.container.dataset.pieceTheme = this.pieceTheme;
        }

        const dests = this._calcDests();
        const inCheck = this._calcCheck();
        const targetOrientation = this.flipped ? "black" : "white";

        const update = {
            fen: this.chess.fen(),
            orientation: targetOrientation,
            turnColor: this.chess.turn() === "w" ? "white" : "black",
            check: inCheck,
            coordinates: this.showCoordinates,
            viewOnly: this.viewOnly,
            animation: {
                enabled: animated,
                duration: animated ? 90 : 0
            },
            highlight: {
                lastMove: true,
                check: true,
                custom: this._buildCustomHighlightMap()
            },
            movable: {
                free: false,
                color: this.viewOnly ? undefined : (this.chess.turn() === "w" ? "white" : "black"),
                dests: dests,
                showDests: this.showLegalMoves
            },
            drawable: {
                autoShapes: this._buildAutoShapes()
            }
        };

        if (this.lastMove) {
            update.lastMove = [this.lastMove.from, this.lastMove.to];
        } else {
            update.lastMove = [];
        }

        this.cg.set(update);
    }

    /**
     * Triggered when a piece is legally moved via Chessground.
     */
    _handleCgMove(orig, dest, metadata) {
        // If user is currently browsing past history, snap authoritative state to that ply first
        if (this.historyIndex !== this.history.length - 1 && this.historyIndex >= 0) {
            this.chess.load(this.history[this.historyIndex]);
        }

        const piece = this.chess.get(orig);
        const isPromotion = piece && piece.type === "p" && (dest[1] === "8" || dest[1] === "1");
        if (isPromotion) {
            const legalPromo = this.chess.moves({ square: orig, verbose: true })
                .some((m) => m.to === dest && m.promotion);
            if (!legalPromo) {
                this._syncFromChess();
                return;
            }
            this._promptPromotion(orig, dest, piece.color);
            return;
        }

        this._commitMove(orig, dest, undefined);
    }

    _promptPromotion(orig, dest, pieceColor) {
        this._closePromotionPicker();
        const overlay = document.createElement("div");
        overlay.className = "promotion-picker-overlay";
        overlay.style.cssText = (
            "position:absolute;inset:0;background:rgba(15,23,42,0.55);z-index:50;"
            + "display:flex;align-items:center;justify-content:center;"
        );

        const card = document.createElement("div");
        card.className = "promotion-picker-card bg-body border border-secondary-subtle rounded p-2 d-flex gap-2 shadow";
        const choices = pieceColor === "w"
            ? [["q", "♕", "Queen"], ["r", "♖", "Rook"], ["b", "♗", "Bishop"], ["n", "♘", "Knight"]]
            : [["q", "♛", "Queen"], ["r", "♜", "Rook"], ["b", "♝", "Bishop"], ["n", "♞", "Knight"]];

        choices.forEach(([code, glyph, title]) => {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "btn btn-outline-light btn-sm px-2 py-1 fs-4 lh-1";
            btn.dataset.promotion = code;
            btn.title = title;
            btn.setAttribute("aria-label", `Promote to ${title}`);
            btn.textContent = glyph;
            btn.addEventListener("click", (e) => {
                e.stopPropagation();
                this._closePromotionPicker();
                this._commitMove(orig, dest, code);
            });
            card.appendChild(btn);
        });

        overlay.addEventListener("click", () => {
            this._closePromotionPicker();
            this._syncFromChess();
        });
        overlay.appendChild(card);

        if (getComputedStyle(this.container).position === "static") {
            this.container.style.position = "relative";
        }
        this._promotionOverlay = overlay;
        this.container.appendChild(overlay);
    }

    _closePromotionPicker() {
        if (this._promotionOverlay && this._promotionOverlay.parentNode) {
            this._promotionOverlay.parentNode.removeChild(this._promotionOverlay);
        }
        this._promotionOverlay = null;
    }

    _commitMove(orig, dest, promotion) {
        const fenBefore = this.chess.fen();
        const moveResult = this.chess.move({ from: orig, to: dest, promotion });
        if (!moveResult) {
            // Revert Chessground if rejected by authoritative chess.js
            this._syncFromChess();
            return;
        }

        this.lastMove = { from: orig, to: dest };
        this.selectedSquare = null;
        this._pushHistory();

        // Check if move involves special secondary piece changes
        // (castling moves the rook, en passant removes enemy pawn, promotion changes piece role)
        const isSpecial = moveResult.flags && (
            moveResult.flags.includes("k") ||
            moveResult.flags.includes("q") ||
            moveResult.flags.includes("e") ||
            moveResult.flags.includes("p")
        );

        if (isSpecial) {
            // For special moves, sync full FEN so rook, captured pawn, or promoted piece updates
            this._syncFromChess();
        } else {
            // For standard moves and regular captures, Chessground's view is ALREADY at `dest`.
            // Only update turnColor, check status, and legal destinations without triggering
            // an unnecessary full-board FEN diff/animation that creates stutter/lag.
            const dests = this._calcDests();
            const inCheck = this._calcCheck();
            this.cg.set({
                check: inCheck,
                turnColor: this.chess.turn() === "w" ? "white" : "black",
                movable: {
                    free: false,
                    color: this.viewOnly ? undefined : (this.chess.turn() === "w" ? "white" : "black"),
                    dests: dests,
                    showDests: this.showLegalMoves
                }
            });
        }

        this.onMove({
            from: orig,
            to: dest,
            san: moveResult.san,
            uci: `${orig}${dest}${promotion || ""}`,
            fenBefore,
            fenAfter: this.chess.fen()
        });
        this.onPositionChange(this.chess.fen());
    }

    // ---------------------------------------------------------------
    // History & Navigation
    // ---------------------------------------------------------------

    _pushHistory(lastMove = null) {
        // Truncate redo future on branching
        this.history = this.history.slice(0, this.historyIndex + 1);
        this.history.push(this.chess.fen());
        if (!this.historyMoves) this.historyMoves = [];
        this.historyMoves = this.historyMoves.slice(0, this.historyIndex + 1);
        this.historyMoves.push(lastMove || (this.lastMove ? { ...this.lastMove } : null));
        this.historyIndex = this.history.length - 1;
    }

    _loadFromHistory(animated = true) {
        if (this.historyIndex < 0 || this.historyIndex >= this.history.length) return;
        this.chess.load(this.history[this.historyIndex]);
        this.selectedSquare = null;
        if (this.historyIndex === 0) {
            this.lastMove = null;
        } else if (this.historyMoves && this.historyMoves[this.historyIndex]) {
            this.lastMove = this.historyMoves[this.historyIndex];
        }
        this._syncFromChess(animated);
        this.onPositionChange(this.getFen());
    }

    undo() {
        if (this.historyIndex <= 0) return;
        this.historyIndex -= 1;
        this._loadFromHistory(true);
    }

    redo() {
        if (this.historyIndex >= this.history.length - 1) return;
        this.historyIndex += 1;
        this._loadFromHistory(true);
    }

    goToStart() {
        this.historyIndex = 0;
        this._loadFromHistory(false);
    }

    goToEnd() {
        this.historyIndex = this.history.length - 1;
        this._loadFromHistory(false);
    }

    goToPly(index) {
        if (index < 0 || index >= this.history.length) return;
        const animated = Math.abs(index - this.historyIndex) === 1;
        this.historyIndex = index;
        this._loadFromHistory(animated);
    }

    // ---------------------------------------------------------------
    // Public API
    // ---------------------------------------------------------------

    loadFen(fen, resetHistory = true) {
        const ok = this.chess.load(fen);
        if (!ok) return false;
        this.selectedSquare = null;
        this.lastMove = null;
        if (resetHistory) {
            this.history = [];
            this.historyMoves = [];
            this.historyIndex = -1;
            this._pushHistory();
        }
        this._syncFromChess(false);
        this.onPositionChange(this.getFen());
        return true;
    }

    reset() {
        this.chess.reset();
        this.selectedSquare = null;
        this.lastMove = null;
        this.history = [];
        this.historyMoves = [];
        this.historyIndex = -1;
        this._pushHistory();
        this._syncFromChess(false);
        this.onPositionChange(this.getFen());
    }

    flipBoard() {
        this.flipped = !this.flipped;
        this._syncFromChess();
    }

    getFen() {
        return this.chess.fen();
    }

    getPgn() {
        return this.chess.pgn();
    }

    isGameOver() {
        return this.chess.isGameOver ? this.chess.isGameOver() : this.chess.game_over();
    }

    setTheme(boardTheme, pieceTheme) {
        if (boardTheme) this.boardTheme = boardTheme;
        if (pieceTheme) this.pieceTheme = pieceTheme;
        this._syncFromChess();
    }

    setArrows(arrows) {
        this.arrows = arrows || [];
        if (this.cg) {
            this.cg.setAutoShapes(this._buildAutoShapes());
        }
    }

    clearArrows() {
        this.arrows = [];
        if (this.cg) {
            this.cg.setAutoShapes([]);
        }
    }

    setCustomHighlights(highlights) {
        this.customHighlights = highlights || {};
        this._syncFromChess();
    }

    clearCustomHighlights() {
        this.customHighlights = {};
        this._syncFromChess();
    }

    setLastMove(from, to) {
        if (from && to) {
            this.lastMove = { from, to };
        } else {
            this.lastMove = null;
        }
        this._syncFromChess();
    }

    setLastMoveUci(uci) {
        if (uci && uci.length >= 4) {
            this.lastMove = { from: uci.slice(0, 2), to: uci.slice(2, 4) };
        } else {
            this.lastMove = null;
        }
        this._syncFromChess();
    }

    render() {
        this._syncFromChess();
    }
}
