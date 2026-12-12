/**
 * Analysis page controller.
 *
 * Wires together: ChessBoardUI (board.js), ChessAPI (engine.js), the
 * evaluation bar, move list, engine lines panel, opening panel, position
 * info panel, and the Chart.js evaluation graph.
 */

(function () {
    const boardConfigEl = document.getElementById("boardConfig");
    const config = JSON.parse(boardConfigEl.textContent);

    let board;
    let evalChart;
    let moveRecords = [];      // { plyNumber, san, uci, fenBefore, fenAfter, classification, evalCp, evalMate }
    let currentGameId = config.gameId || null;
    let analyzeDebounceTimer = null;
    let autoAnalyzeEnabled = config.autoAnalyze !== false;
    let engineDepth = config.engineDepth || 16;
    let engineMultiPv = config.engineMultiPv || 3;
    let lastKnownOpening = null;
    let lastAnalyzedFen = null;
    let lastTopLine = null;      // { eval_cp, eval_mate, pv_san: [...] } from the most recent /api/analyze call
    let aiSuggestionCacheFen = null;

    const els = {
        evalBarWhite: document.getElementById("evalBarWhite"),
        evalBarLabel: document.getElementById("evalBarLabel"),
        engineLines: document.getElementById("engineLinesContainer"),
        engineThinking: document.getElementById("engineThinking"),
        moveList: document.getElementById("moveListContainer"),
        openingName: document.getElementById("openingName"),
        openingEco: document.getElementById("openingEco"),
        positionTurn: document.getElementById("positionTurn"),
        positionFlags: document.getElementById("positionFlags"),
        materialDiff: document.getElementById("materialDiff"),
        capturedWhite: document.getElementById("capturedByWhite"),
        capturedBlack: document.getElementById("capturedByBlack"),
        fenInput: document.getElementById("fenInput"),
        pgnInput: document.getElementById("pgnInput"),
        gameTitleInput: document.getElementById("gameTitleInput"),
        saveStatus: document.getElementById("saveStatus"),
        bestMoveCallout: document.getElementById("bestMoveCallout"),
        reviewProgressWrapper: document.getElementById("reviewProgressWrapper"),
        reviewProgressBar: document.getElementById("reviewProgressBar"),
        reviewProgressLabel: document.getElementById("reviewProgressLabel"),
        aiCoachProgressWrapper: document.getElementById("aiCoachProgressWrapper"),
        aiCoachProgressBar: document.getElementById("aiCoachProgressBar"),
        aiCoachProgressLabel: document.getElementById("aiCoachProgressLabel"),
        aiCoachProgressCount: document.getElementById("aiCoachProgressCount"),
        playerSideSelect: document.getElementById("playerSideSelect"),
        aiSummarizeBtn: document.getElementById("btnAiSummarizeGame"),
        aiSummaryStatus: document.getElementById("aiSummaryStatus"),
        aiSummaryOutput: document.getElementById("aiSummaryOutput"),
        aiSuggestionBox: document.getElementById("aiMoveSuggestionBox"),
        aiSuggestionText: document.getElementById("aiMoveSuggestionText"),
        aiSuggestionPrompt: document.getElementById("aiMoveSuggestionPrompt"),
        btnGetAiSuggestion: document.getElementById("btnGetAiSuggestion"),
        btnRefreshAiSuggestion: document.getElementById("btnRefreshAiSuggestion"),
        btnViewGameReport: document.getElementById("btnViewGameReport"),
    };

    let blunderActiveRecord = null;
    let variationPlyIndex = 0;
    let variationMoves = [];
    let variationMovesUci = [];
    let blunderTrainingMode = false;
    let isAutoCoachingRunning = false;
    let currentGameHeaders = {};
    let manualOrientation = false;

    function syncOrientationVisuals() {
        const wrapper = els.evalBarWhite ? els.evalBarWhite.parentElement : null;
        if (wrapper) {
            wrapper.classList.toggle("flipped", Boolean(board && board.flipped));
        }
        if (typeof lastTopLine !== "undefined" && lastTopLine) {
            updateEvalBar(lastTopLine, lastAnalyzedFen);
        }
        updateEvalChart();
    }

    function applyAutoOrientation() {
        if (manualOrientation) return;
        const sideSelect = els.playerSideSelect ? els.playerSideSelect.value : "white";
        const shouldBeFlipped = (sideSelect === "black");
        if (board.flipped !== shouldBeFlipped) {
            board.flipped = shouldBeFlipped;
            board.render();
        }
        syncOrientationVisuals();
    }

    function updateNameplates() {
        const topName = document.getElementById("playerTopName");
        const bottomName = document.getElementById("playerBottomName");
        const topStatus = document.getElementById("playerTopStatus");
        const bottomStatus = document.getElementById("playerBottomStatus");
        if (!topName || !bottomName) return;

        let whiteName = currentGameHeaders.White || "White";
        let blackName = currentGameHeaders.Black || "Black";
        let whiteRating = (currentGameHeaders.WhiteElo && currentGameHeaders.WhiteElo !== "?") ? ` (${currentGameHeaders.WhiteElo})` : "";
        let blackRating = (currentGameHeaders.BlackElo && currentGameHeaders.BlackElo !== "?") ? ` (${currentGameHeaders.BlackElo})` : "";
        
        let whiteFull = `${whiteName}${whiteRating}`;
        let blackFull = `${blackName}${blackRating}`;

        const sideSelect = els.playerSideSelect ? els.playerSideSelect.value : "white";
        if (sideSelect === "white") whiteFull = `${whiteFull} — You`;
        if (sideSelect === "black") blackFull = `${blackFull} — You`;

        const result = currentGameHeaders.Result || "*";
        
        if (board.flipped) {
            topName.textContent = whiteFull;
            topStatus.textContent = (result !== "*" && result.includes("1-0")) ? "Winner" : "";
            bottomName.textContent = blackFull;
            bottomStatus.textContent = (result !== "*" && result.includes("0-1")) ? "Winner" : "";
        } else {
            topName.textContent = blackFull;
            topStatus.textContent = (result !== "*" && result.includes("0-1")) ? "Winner" : "";
            bottomName.textContent = whiteFull;
            bottomStatus.textContent = (result !== "*" && result.includes("1-0")) ? "Winner" : "";
        }
    }

    function init() {
        board = new ChessBoardUI("chessBoard", {
            fen: config.initialFen,
            boardTheme: config.boardTheme,
            pieceTheme: config.pieceTheme,
            showCoordinates: config.showCoordinates,
            showLegalMoves: config.showLegalMoves,
            onMove: handleMove,
        });

        initEvalChart();
        bindControlButtons();
        bindKeyboardNavigation();
        bindImportExport();
        bindAiSummary();
        bindAiSuggestion();
        bindBlunderPanelButtons();
        bindReportButton();
        refreshPositionPanels(config.initialFen);
        scheduleAnalysis(config.initialFen);

        if (config.gameId) {
            ChessAPI.getGame(config.gameId)
                .then((data) => {
                    currentGameId = data.id || config.gameId;
                    loadMoveRecordsFromServer(data.moves, data.headers, data.title, data.id);
                    if (data.owner_side && els.playerSideSelect) {
                        els.playerSideSelect.value = data.owner_side;
                    }
                    if (data.title && els.gameTitleInput) {
                        els.gameTitleInput.value = data.title;
                    }
                    if (data.moves && data.moves.some((m) => m.classification)) {
                        const hasUncoached = data.moves.some((m) => !m.ai_commentary);
                        if (hasUncoached) {
                            startAutoCoaching();
                        }
                    }
                    applyAutoOrientation();
                    updateNameplates();
                })
                .catch((err) => console.warn("Could not load saved game moves:", err));
        } else {
            applyAutoOrientation();
            updateNameplates();
        }
    }

    // ---------------------------------------------------------------
    // Board control buttons
    // ---------------------------------------------------------------

    function bindControlButtons() {
        const on = (id, fn) => {
            const el = document.getElementById(id);
            if (el) el.addEventListener("click", fn);
        };

        const btnFlip = document.getElementById("btnFlip");
        if (btnFlip) {
            btnFlip.addEventListener("click", () => {
                manualOrientation = true;
                board.flipBoard();
                updateNameplates();
                syncOrientationVisuals();
            });
        }
        
        if (els.playerSideSelect) {
            els.playerSideSelect.addEventListener("change", () => {
                manualOrientation = false;
                applyAutoOrientation();
                updateNameplates();
            });
        }

        on("btnUndo", () => { board.undo(); syncAfterNav(); });
        on("btnRedo", () => { board.redo(); syncAfterNav(); });
        on("btnReset", () => {
            board.reset();
            moveRecords = [];
            renderMoveList();
            resetEvalChart();
            syncAfterNav();
        });
        on("btnGoStart", () => { board.goToStart(); syncAfterNav(); });
        on("btnGoEnd", () => { board.goToEnd(); syncAfterNav(); });
        on("btnPrev", () => { board.undo(); syncAfterNav(); });
        on("btnNext", () => { board.redo(); syncAfterNav(); });

        on("btnCopyFen", async () => {
            try {
                await navigator.clipboard.writeText(board.getFen());
                flashStatus(els.saveStatus, "FEN copied to clipboard.", "text-success");
            } catch (e) {
                flashStatus(els.saveStatus, "Could not copy FEN.", "text-danger");
            }
        });

        on("btnSaveGame", saveCurrentGame);

        const boardThemeSelect = document.getElementById("boardThemeSelect");
        const pieceThemeSelect = document.getElementById("pieceThemeSelect");
        if (boardThemeSelect) {
            boardThemeSelect.addEventListener("change", (e) => board.setTheme(e.target.value, null));
        }
        if (pieceThemeSelect) {
            pieceThemeSelect.addEventListener("change", (e) => board.setTheme(null, e.target.value));
        }

        const autoAnalyzeToggle = document.getElementById("autoAnalyzeToggle");
        if (autoAnalyzeToggle) {
            autoAnalyzeToggle.addEventListener("change", (e) => { autoAnalyzeEnabled = e.target.checked; });
        }
        const depthInput = document.getElementById("engineDepthInput");
        if (depthInput) {
            depthInput.addEventListener("change", (e) => { engineDepth = parseInt(e.target.value, 10) || 16; });
        }
    }

    function bindKeyboardNavigation() {
        document.addEventListener("keydown", (e) => {
            const tag = (e.target && e.target.tagName) ? e.target.tagName.toLowerCase() : "";
            if (tag === "input" || tag === "textarea" || (e.target && e.target.isContentEditable)) return;

            if (e.key === "ArrowLeft") {
                e.preventDefault();
                board.undo();
                syncAfterNav();
            } else if (e.key === "ArrowRight") {
                e.preventDefault();
                board.redo();
                syncAfterNav();
            } else if (e.key === "ArrowUp" || e.key === "Home") {
                e.preventDefault();
                board.goToStart();
                syncAfterNav();
            } else if (e.key === "ArrowDown" || e.key === "End") {
                e.preventDefault();
                board.goToEnd();
                syncAfterNav();
            } else if (e.key === "f" || e.key === "F") {
                e.preventDefault();
                manualOrientation = true;
                board.flipBoard();
                updateNameplates();
            }
        });
    }

    let singleCoachDebounceTimer = null;

    function syncAfterNav() {
        if (singleCoachDebounceTimer) {
            clearTimeout(singleCoachDebounceTimer);
            singleCoachDebounceTimer = null;
        }

        const activePly = board.historyIndex;
        const currentRec = (activePly > 0 && moveRecords[activePly - 1]) ? moveRecords[activePly - 1] : null;

        if (currentRec && currentRec.uci && currentRec.uci.length >= 4) {
            board.lastMove = { from: currentRec.uci.slice(0, 2), to: currentRec.uci.slice(2, 4) };
        } else if (activePly === 0) {
            board.lastMove = null;
        }

        refreshPositionPanels(board.getFen());
        scheduleAnalysis(board.getFen());
        highlightActiveMoveChip();

        if (currentRec) {
            showBestMoveCallout(currentRec);
        } else {
            if (els.bestMoveCallout) els.bestMoveCallout.innerHTML = "";
            board.clearArrows();
            board.clearCustomHighlights();
        }
    }

    // ---------------------------------------------------------------
    // Move handling / classification
    // ---------------------------------------------------------------

    function handleMove(moveEvent) {
        if (blunderTrainingMode) {
            handleBlunderTrainingMove(moveEvent);
            return;
        }

        refreshPositionPanels(moveEvent.fenAfter);

        // If user branched after navigating backward, truncate moveRecords to match board history
        if (board && board.historyIndex !== undefined && board.historyIndex <= moveRecords.length) {
            moveRecords = moveRecords.slice(0, Math.max(0, board.historyIndex - 1));
        }

        const meta = moveMetaFromFen(moveEvent.fenBefore);
        const plyNumber = meta.plyNumber;
        const provisionalRecord = {
            plyNumber,
            side: meta.isWhite ? "white" : "black",
            san: moveEvent.san,
            uci: moveEvent.uci,
            fenBefore: moveEvent.fenBefore,
            fenAfter: moveEvent.fenAfter,
            classification: null,
            evalCpBefore: null,
            evalMateBefore: null,
            evalCp: null,
            evalMate: null,
            bestMoveUci: null,
            bestMoveSan: null,
        };
        moveRecords.push(provisionalRecord);
        requestAnimationFrame(() => {
            renderMoveList();
        });

        // Kick off both: full-position analysis (for panels) and per-move
        // classification (for the move list badge + eval graph point).
        scheduleAnalysis(moveEvent.fenAfter);

        if (autoAnalyzeEnabled) {
            const prevRecord = moveRecords.length >= 2 ? moveRecords[moveRecords.length - 2] : null;
            const prevWait = prevRecord && prevRecord._analyzePromise ? prevRecord._analyzePromise : Promise.resolve();
            provisionalRecord._analyzePromise = prevWait.then(() => {
                const opts = {
                    prev_opp_delta_w: prevRecord && prevRecord.deltaW !== undefined ? prevRecord.deltaW : null,
                    allow_book: prevRecord ? prevRecord.classification === "Book Move" : true,
                };
                return ChessAPI.analyzeMove(moveEvent.fenBefore, moveEvent.uci, engineDepth, opts);
            })
                .then((result) => {
                    provisionalRecord.classification = result.classification;
                    provisionalRecord.deltaW = result.delta_w;
                    provisionalRecord.evalCpBefore = result.eval_cp_before;
                    provisionalRecord.evalMateBefore = result.eval_mate_before;
                    provisionalRecord.evalCp = result.eval_cp_after;
                    provisionalRecord.evalMate = result.eval_mate_after;
                    provisionalRecord.bestMoveUci = result.best_move_uci;
                    provisionalRecord.bestMoveSan = result.best_move_san;
                    renderMoveList();
                    appendEvalChartPoint(plyNumber, result.eval_cp_after, result.eval_mate_after);
                })
                .catch((err) => console.warn("Move classification failed:", err));
        }
    }

    function renderMoveList() {
        els.moveList.innerHTML = "";
        let i = 0;
        while (i < moveRecords.length) {
            const first = moveRecords[i];
            const firstIsWhite = isWhiteMoveFromRecord(first);
            const moveNum = Math.ceil(first.plyNumber / 2);

            const row = document.createElement("div");
            row.className = "d-flex align-items-center flex-wrap";

            const moveNumber = document.createElement("span");
            moveNumber.className = "text-muted me-2";
            moveNumber.style.minWidth = "2rem";

            if (firstIsWhite) {
                moveNumber.textContent = `${moveNum}.`;
                row.appendChild(moveNumber);
                row.appendChild(buildMoveChip(first, i + 1));
                const next = moveRecords[i + 1];
                if (next && !isWhiteMoveFromRecord(next)) {
                    row.appendChild(buildMoveChip(next, i + 2));
                    i += 2;
                } else {
                    i += 1;
                }
            } else {
                moveNumber.textContent = `${moveNum}...`;
                row.appendChild(moveNumber);
                row.appendChild(buildMoveChip(first, i + 1));
                i += 1;
            }

            els.moveList.appendChild(row);
        }
        els.moveList.scrollTop = els.moveList.scrollHeight;
    }

    function buildMoveChip(record, historyIdx) {
        const chip = document.createElement("span");
        chip.className = "move-chip";
        chip.dataset.ply = record.plyNumber;
        chip.dataset.historyIndex = historyIdx;
        chip.textContent = record.san;

        if (record.classification) {
            const meta = window.getClassificationMeta ? window.getClassificationMeta(record.classification) : null;
            const badge = document.createElement("span");
            badge.className = "classification-circle-icon classification-circle-sm ms-1";
            badge.style.backgroundColor = meta ? meta.color : classificationColor(record.classification);
            badge.style.color = (meta && meta.textColor) || "#ffffff";
            badge.innerHTML = window.classificationIconInnerHtml
                ? window.classificationIconInnerHtml(record.classification)
                : escapeHtml(classificationAbbrev(record.classification));
            badge.title = meta ? meta.label : record.classification;
            chip.appendChild(badge);
        }

        chip.addEventListener("click", () => {
            if (record.fenAfter) {
                board.chess.load(record.fenAfter);
                board.historyIndex = historyIdx;
                board.setLastMoveUci(record.uci);
            } else {
                board.goToPly(historyIdx);
            }
            refreshPositionPanels(board.getFen());
            scheduleAnalysis(board.getFen());
            highlightActiveMoveChip();
            showBestMoveCallout(record);
        });

        return chip;
    }

    /**
     * Show Stockfish move analysis callout and draw arrows for alternatives,
     * integrated with an interactive AI Move Coach explanation.
     */
    function formatAiCoachingCard(comment, record) {
        if (!comment) return "";

        let data = comment;
        if (typeof comment === "string") {
            try {
                data = JSON.parse(comment);
            } catch (e) {
                data = { what_happened: comment };
            }
        }

        const sourceBadge = data.source === "gemini"
            ? '<span class="badge bg-primary-subtle text-primary border border-primary-subtle small"><i data-lucide="sparkles" class="lucide-icon me-1"></i>Gemini Coach</span>'
            : '<span class="badge bg-secondary-subtle text-light border border-secondary small"><i data-lucide="cpu" class="lucide-icon me-1"></i>Engine Coach</span>';

        const whatHappened = data.what_happened || data.explanation || "";
        const enginePerspective = data.engine_perspective || "";
        const coachingLesson = data.coaching_lesson || "";

        return `
            <div class="ai-coach-card card bg-body-tertiary border-secondary-subtle p-3 mt-3 shadow-sm rounded-3">
                <div class="d-flex justify-content-between align-items-center mb-2 pb-2 border-bottom border-secondary">
                    <div class="d-flex align-items-center gap-2">
                        <i data-lucide="bot" class="lucide-icon text-primary fs-5"></i>
                        <span class="text-body fw-bold">AI Move Coach</span>
                        ${sourceBadge}
                    </div>
                    <button id="btnRegenerateAiCoach" class="btn btn-sm btn-outline-secondary py-0 px-2" style="font-size: 0.75rem;" title="Regenerate this move explanation">
                        <i data-lucide="rotate-cw" class="lucide-icon me-1"></i>Regenerate
                    </button>
                </div>

                ${whatHappened ? `
                <div class="mb-2">
                    <div class="text-info small fw-bold text-uppercase mb-1" style="letter-spacing: 0.5px;">
                        <i data-lucide="info" class="lucide-icon me-1"></i>What Happened
                    </div>
                    <div class="text-body small lh-sm">${escapeHtml(whatHappened)}</div>
                </div>` : ''}

                ${enginePerspective ? `
                <div class="mb-2">
                    <div class="text-warning small fw-bold text-uppercase mb-1" style="letter-spacing: 0.5px;">
                        <i data-lucide="cpu" class="lucide-icon me-1"></i>Engine Perspective
                    </div>
                    <div class="text-body small lh-sm">${escapeHtml(enginePerspective)}</div>
                </div>` : ''}

                ${coachingLesson ? `
                <div>
                    <div class="text-success small fw-bold text-uppercase mb-1" style="letter-spacing: 0.5px;">
                        <i data-lucide="graduation-cap" class="lucide-icon me-1"></i>Coaching Lesson
                    </div>
                    <div class="text-body small lh-sm">${escapeHtml(coachingLesson)}</div>
                </div>` : ''}
            </div>
        `;
    }

    /**
     * Show/hide a callout banner right above the blunder panel displaying
     * the active move's classification badge, Stockfish's suggested alternative,
     * and the automatic AI Coaching explanation.
     */
    function showBestMoveCallout(record) {
        if (!els.bestMoveCallout) return;

        if (!record || !record.san) {
            els.bestMoveCallout.innerHTML = "";
            board.clearArrows();
            board.clearCustomHighlights();
            return;
        }

        const isBlunderOrMistake = ["Blunder", "Mistake", "Inaccuracy", "Miss"].includes(record.classification);

        // Draw arrow if best move available and different from played move
        if (record.bestMoveUci && record.bestMoveUci !== record.uci) {
            const bestFrom = record.bestMoveUci.slice(0, 2);
            const bestTo = record.bestMoveUci.slice(2, 4);
            const color = classificationColor(record.classification || "Best");
            board.setArrows([{ from: bestFrom, to: bestTo, color }]);
        } else {
            board.clearArrows();
        }

        const color = classificationColor(record.classification || "Best");
        const meta = window.getClassificationMeta ? window.getClassificationMeta(record.classification) : null;
        const circleHtml = record.classification && window.renderClassificationCircleHtml
            ? window.renderClassificationCircleHtml(record.classification, "classification-circle-sm me-1")
            : "";
        const classBadge = record.classification
            ? `<span class="d-inline-flex align-items-center fw-bold small me-2" style="color:${color};">${circleHtml}${escapeHtml(meta ? meta.label : record.classification)}</span>`
            : '';

        let engineMsg = `<strong>Move ${record.plyNumber}: ${escapeHtml(record.san)}</strong>`;
        if (record.bestMoveSan && record.bestMoveSan !== record.san) {
            engineMsg += ` &mdash; Suggested alternative: <strong>${escapeHtml(record.bestMoveSan)}</strong>`;
        }

        let blunderBtnHtml = '';
        if (isBlunderOrMistake) {
            const btnClass = record.classification === "Blunder" ? "btn-danger" : (record.classification === "Miss" ? "btn-danger" : "btn-warning text-dark");
            blunderBtnHtml = `
                <button id="btnOpenBlunderPanel" class="btn btn-sm ${btnClass} py-1 px-3 fw-bold ms-auto">
                    <i data-lucide="help-circle" class="lucide-icon me-1"></i>Why was this a ${escapeHtml(record.classification)}?
                </button>
            `;
        }

        let aiSectionHtml = '';
        if (record.aiComment) {
            aiSectionHtml = formatAiCoachingCard(record.aiComment, record);
        } else if (isAutoCoachingRunning) {
            aiSectionHtml = `
                <div class="card bg-body-tertiary border-secondary-subtle p-3 mt-3 shadow-sm rounded-3">
                    <div class="d-flex align-items-center justify-content-between">
                        <span class="text-body small">
                            <i data-lucide="loader-2" class="lucide-icon lucide-spin me-2 text-primary"></i>Generating AI coaching explanation...
                        </span>
                        <span class="badge bg-secondary-subtle text-body small">In progress</span>
                    </div>
                </div>
            `;
        } else if (window.IS_AUTHENTICATED && record.classification) {
            aiSectionHtml = `
                <div id="aiMoveAutoLoadingBox" class="card bg-body-tertiary border-secondary-subtle p-3 mt-3 shadow-sm rounded-3">
                    <div class="d-flex align-items-center justify-content-between">
                        <span class="text-body small">
                            <i data-lucide="loader-2" class="lucide-icon lucide-spin me-2 text-primary"></i>Analyzing move with AI Coach...
                        </span>
                    </div>
                </div>
            `;
            if (singleCoachDebounceTimer) clearTimeout(singleCoachDebounceTimer);
            singleCoachDebounceTimer = setTimeout(() => {
                fetchSingleMoveCoach(record);
            }, 600);
        } else if (window.IS_AUTHENTICATED) {
            aiSectionHtml = `
                <div class="card bg-body-tertiary border-secondary-subtle p-2 mt-2">
                    <div class="d-flex justify-content-between align-items-center">
                        <span class="text-muted small">
                            <i data-lucide="bot" class="lucide-icon me-1 text-primary"></i>Run Game Review to enable automatic AI move coaching.
                        </span>
                    </div>
                </div>
            `;
        }

        els.bestMoveCallout.innerHTML = `
            <div class="alert alert-secondary py-2 px-3 mb-0">
                <div class="d-flex align-items-center gap-2 flex-wrap">
                    ${classBadge}
                    <span>${engineMsg}</span>
                    ${blunderBtnHtml}
                </div>
                ${aiSectionHtml}
            </div>`;

        if (window.refreshLucideIcons) {
            window.refreshLucideIcons(els.bestMoveCallout);
        }

        const blunderBtn = document.getElementById("btnOpenBlunderPanel");
        if (blunderBtn) {
            blunderBtn.addEventListener("click", () => openBlunderExplanationPanel(record));
        }

        const regenBtn = document.getElementById("btnRegenerateAiCoach");
        if (regenBtn) {
            regenBtn.addEventListener("click", () => {
                record.aiComment = null;
                showBestMoveCallout(record);
                fetchSingleMoveCoach(record, true);
            });
        }
    }

    function openBlunderExplanationPanel(record) {
        blunderActiveRecord = record;
        variationPlyIndex = 0;
        variationMoves = [];
        variationMovesUci = [];
        blunderTrainingMode = false;

        const panel = document.getElementById("blunderExplanationPanel");
        if (!panel) return;

        panel.classList.remove("d-none");
        if (window.innerWidth < 1200) {
            panel.scrollIntoView({ behavior: "smooth", block: "start" });
        }

        const badge = document.getElementById("blunderPanelBadge");
        const title = document.getElementById("blunderPanelTitle");
        const moveLabel = document.getElementById("blunderPanelMoveLabel");
        const playedMoveEl = document.getElementById("blunderPanelPlayedMove");
        const evalAfterEl = document.getElementById("blunderPanelEvalAfter");
        const evalBeforeEl = document.getElementById("blunderPanelEvalBefore");
        const bestMoveEl = document.getElementById("blunderPanelBestMove");
        const bestEvalEl = document.getElementById("blunderPanelBestEval");
        const cplLossEl = document.getElementById("blunderPanelCplLoss");
        const coachStatusEl = document.getElementById("blunderPanelCoachStatus");
        const engineDepthEl = document.getElementById("blunderPanelEngineDepth");
        const feedbackEl = document.getElementById("variationTrainingFeedback");
        const loadingEl = document.getElementById("blunderExplanationLoading");
        const textEl = document.getElementById("blunderExplanationText");

        const color = classificationColor(record.classification || "Mistake");
        const meta = window.getClassificationMeta ? window.getClassificationMeta(record.classification) : null;
        if (badge) {
            const innerIcon = window.classificationIconInnerHtml
                ? window.classificationIconInnerHtml(record.classification)
                : escapeHtml(classificationAbbrev(record.classification));
            badge.innerHTML = `<span class="d-inline-flex align-items-center gap-1">${innerIcon}<span>${escapeHtml(meta ? meta.label : record.classification)}</span></span>`;
            badge.style.backgroundColor = color;
            badge.style.color = (meta && meta.textColor) || "#ffffff";
        }
        if (title) {
            title.textContent = `Why Was This a ${record.classification}?`;
        }
        if (moveLabel) {
            const moveNumber = Math.ceil(record.plyNumber / 2);
            const isWhite = isWhiteMoveFromRecord(record);
            const sideStr = isWhite ? "White" : "Black";
            moveLabel.textContent = `Move ${moveNumber}${isWhite ? "" : "..."} (${sideStr}): ${record.san}`;
        }
        if (playedMoveEl) playedMoveEl.textContent = record.san;
        if (evalAfterEl) evalAfterEl.textContent = formatEval(record.evalCp, record.evalMate, record.fenAfter);
        if (evalBeforeEl) {
            const hasBefore = (record.evalCpBefore !== undefined && record.evalCpBefore !== null) ||
                (record.evalMateBefore !== undefined && record.evalMateBefore !== null);
            evalBeforeEl.textContent = hasBefore
                ? `Before move: ${formatEval(record.evalCpBefore, record.evalMateBefore, record.fenBefore)}`
                : "Before move: —";
        }
        if (bestMoveEl) bestMoveEl.textContent = record.bestMoveSan || record.bestMoveUci || "Best Move";
        if (bestEvalEl) bestEvalEl.textContent = "Calculating...";
        if (cplLossEl) cplLossEl.textContent = "Analyzing loss...";
        if (coachStatusEl) coachStatusEl.textContent = "Stockfish Grounded";
        if (feedbackEl) {
            feedbackEl.classList.add("d-none");
            feedbackEl.innerHTML = "";
        }

        highlightBlunderPositions(record);

        if (loadingEl) loadingEl.classList.remove("d-none");
        if (textEl) textEl.innerHTML = "";

        updateVariationExplorerUI();

        fetchBlunderExplanationData(record, {
            loadingEl,
            textEl,
            coachStatusEl,
            engineDepthEl,
            bestEvalEl,
            cplLossEl
        });
    }

    function fetchBlunderExplanationData(record, ui) {
        ChessAPI.explainBlunder({
            fen_before: record.fenBefore,
            played_san: record.san,
            played_uci: record.uci,
            ply_number: record.plyNumber,
            classification: record.classification,
            eval_cp_before: record.evalCpBefore !== undefined ? record.evalCpBefore : null,
            eval_mate_before: record.evalMateBefore !== undefined ? record.evalMateBefore : null,
            eval_cp_after: record.evalCp,
            eval_mate_after: record.evalMate !== undefined ? record.evalMate : null,
            best_move_uci: record.bestMoveUci,
            best_move_san: record.bestMoveSan,
        }).then((result) => {
            if (ui.loadingEl) ui.loadingEl.classList.add("d-none");
            if (ui.coachStatusEl) {
                ui.coachStatusEl.textContent = result.cached ? "Cached Explanation" : (result.ai_available ? "AI Grounded" : "Engine Fallback");
            }
            if (ui.engineDepthEl) {
                ui.engineDepthEl.innerHTML = `<i data-lucide="cpu" class="lucide-icon me-1"></i>Stockfish Depth ${result.engine_depth || 16}`;
            }
            if (ui.bestEvalEl) ui.bestEvalEl.textContent = result.best_eval_str;
            if (ui.cplLossEl) ui.cplLossEl.textContent = `${result.centipawn_loss} cp lost`;

            let pvSan = result.pv_moves_san || [];
            let pvUci = result.pv_moves_uci || [];
            if (!pvSan.length && result.best_move_san) {
                pvSan = [result.best_move_san];
                pvUci = result.best_move_uci ? [result.best_move_uci] : [];
            }
            variationMoves = pvSan.slice(0, 6);
            variationMovesUci = pvUci.slice(0, 6);
            variationPlyIndex = 0;
            updateVariationExplorerUI();

            if (ui.textEl) {
                renderBlunderExplanationText(result.explanation, ui.textEl);
            }
        }).catch((err) => {
            if (ui.loadingEl) ui.loadingEl.classList.add("d-none");
            if (ui.coachStatusEl) ui.coachStatusEl.textContent = "Engine Fallback";
            if (ui.bestEvalEl) ui.bestEvalEl.textContent = formatEval(record.evalCp, record.evalMate, record.fenAfter);
            if (ui.cplLossEl) ui.cplLossEl.textContent = "Loss calculated";

            if (record.bestMoveSan) {
                variationMoves = [record.bestMoveSan];
                variationMovesUci = record.bestMoveUci ? [record.bestMoveUci] : [];
                variationPlyIndex = 0;
                updateVariationExplorerUI();
            }

            if (ui.textEl) {
                ui.textEl.innerHTML = `
                    <div class="alert alert-secondary py-2 px-3 small mb-0">
                        <div class="fw-semibold text-warning mb-1"><i data-lucide="info" class="lucide-icon me-1"></i>Engine Alternative Ready</div>
                        <div>Stockfish recommends <strong>${escapeHtml(record.bestMoveSan || record.bestMoveUci || "an alternative move")}</strong> to preserve your advantage.</div>
                        <div class="text-muted mt-1" style="font-size:0.75rem;">(AI Coach commentary temporarily offline: ${escapeHtml(err.message || "fallback mode")})</div>
                    </div>
                `;
            }
        });
    }

    function highlightBlunderPositions(record) {
        const hl = {};
        if (record.uci && record.uci.length >= 4) {
            hl[record.uci.slice(0, 2)] = "blunder-square-played";
            hl[record.uci.slice(2, 4)] = "blunder-square-played";
        }
        if (record.bestMoveUci && record.bestMoveUci.length >= 4) {
            hl[record.bestMoveUci.slice(0, 2)] = "blunder-square-best";
            hl[record.bestMoveUci.slice(2, 4)] = "blunder-square-best";
            board.setArrows([{
                from: record.bestMoveUci.slice(0, 2),
                to: record.bestMoveUci.slice(2, 4),
                color: "#26c2a3",
            }]);
        }
        board.setCustomHighlights(hl);
    }

    function renderBlunderExplanationText(rawText, container) {
        if (!rawText) {
            container.innerHTML = '<p class="text-muted small mb-0">No commentary generated.</p>';
            return;
        }

        const points = rawText.split(/\n(?=[0-9]\. )/);
        if (points.length > 1) {
            const icons = [
                { name: 'lightbulb', color: 'text-info' },
                { name: 'alert-triangle', color: 'text-danger' },
                { name: 'crown', color: 'text-success' },
                { name: 'graduation-cap', color: 'text-warning' }
            ];
            container.innerHTML = points.map((p, idx) => {
                const trimmed = p.trim();
                const icon = icons[idx % icons.length];
                return `
                    <div class="p-2 mb-2 rounded bg-body-tertiary border-start border-3 border-primary">
                        <i data-lucide="${icon.name}" class="lucide-icon ${icon.color} me-1"></i>${escapeHtml(trimmed)}
                    </div>`;
            }).join("");
        } else {
            const paragraphs = rawText.split(/\n{2,}/).map(p => `<p class="mb-2">${escapeHtml(p.trim())}</p>`).join("");
            container.innerHTML = `<div class="p-2 border rounded bg-body-tertiary">${paragraphs}</div>`;
        }
    }

    function updateVariationExplorerUI() {
        const plyBadge = document.getElementById("variationPlyBadge");
        const notationBar = document.getElementById("variationNotationBar");
        const btnPrev = document.getElementById("btnVarPrev");
        const btnNext = document.getElementById("btnVarNext");

        const totalPlies = variationMoves.length;
        if (plyBadge) {
            plyBadge.textContent = totalPlies > 0 ? `Ply ${variationPlyIndex} / ${totalPlies}` : 'Variation (6 Plies)';
        }

        if (btnPrev) {
            btnPrev.disabled = variationPlyIndex <= 0;
        }
        if (btnNext) {
            btnNext.disabled = variationPlyIndex >= totalPlies;
        }

        if (notationBar) {
            if (!totalPlies) {
                notationBar.innerHTML = `<span class="text-muted small">Loading Stockfish alternative line...</span>`;
                return;
            }

            const html = variationMoves.map((m, idx) => {
                const plyNum = idx + 1;
                const isCurrent = plyNum === variationPlyIndex;
                const bgClass = isCurrent ? 'bg-primary text-light px-2 py-0 rounded fw-bold' : 'text-body-secondary';
                return `<span class="${bgClass}">${plyNum}. ${escapeHtml(m)}</span>`;
            }).join(" &nbsp; ");

            notationBar.innerHTML = html;
        }
    }

    function applyVariationPly(targetPly) {
        if (!blunderActiveRecord || !blunderActiveRecord.fenBefore) return;
        const maxPly = variationMoves.length;
        const nextPly = Math.max(0, Math.min(targetPly, maxPly));
        variationPlyIndex = nextPly;
        blunderTrainingMode = false;

        board.chess.load(blunderActiveRecord.fenBefore);

        let lastUci = null;
        for (let i = 0; i < nextPly; i++) {
            const san = variationMoves[i];
            try {
                const moveRes = board.chess.move(san);
                if (moveRes) {
                    lastUci = moveRes.from + moveRes.to + (moveRes.promotion || "");
                }
            } catch (e) {
                console.warn("Could not play variation move:", san, e);
            }
        }

        board.clearCustomHighlights();
        board.clearArrows();
        if (lastUci) {
            board.setLastMoveUci(lastUci);
            const fromSq = lastUci.slice(0, 2);
            const toSq = lastUci.slice(2, 4);
            board.setCustomHighlights({
                [fromSq]: "blunder-square-best",
                [toSq]: "blunder-square-best"
            });
            board.setArrows([{
                from: fromSq,
                to: toSq,
                color: "#26c2a3"
            }]);
        } else {
            board.setLastMoveUci(null);
        }

        board.render();
        refreshPositionPanels(board.getFen());
        updateVariationExplorerUI();
    }

    function bindBlunderPanelButtons() {
        const btnClose = document.getElementById("btnCloseBlunderPanel");
        const btnPlayed = document.getElementById("btnVarPlayed");
        const btnBest = document.getElementById("btnVarBest");
        const btnPrev = document.getElementById("btnVarPrev");
        const btnNext = document.getElementById("btnVarNext");
        const btnTryMove = document.getElementById("btnVarTryMove");
        const btnReset = document.getElementById("btnVarReset");
        const btnRefresh = document.getElementById("btnRefreshBlunderExplanation");
        const feedbackEl = document.getElementById("variationTrainingFeedback");

        if (btnClose) {
            btnClose.addEventListener("click", () => {
                const panel = document.getElementById("blunderExplanationPanel");
                if (panel) panel.classList.add("d-none");
                blunderTrainingMode = false;
                board.clearCustomHighlights();
                board.clearArrows();
                if (blunderActiveRecord && blunderActiveRecord.fenAfter) {
                    board.chess.load(blunderActiveRecord.fenAfter);
                    board.historyIndex = blunderActiveRecord.plyNumber;
                    board.setLastMoveUci(blunderActiveRecord.uci);
                    board.render();
                    refreshPositionPanels(board.getFen());
                }
            });
        }

        if (btnPlayed) {
            btnPlayed.addEventListener("click", () => {
                if (!blunderActiveRecord) return;
                blunderTrainingMode = false;
                if (feedbackEl) feedbackEl.classList.add("d-none");
                board.chess.load(blunderActiveRecord.fenAfter);
                board.setLastMoveUci(blunderActiveRecord.uci);
                board.clearCustomHighlights();
                board.clearArrows();
                const hl = {};
                if (blunderActiveRecord.uci && blunderActiveRecord.uci.length >= 4) {
                    hl[blunderActiveRecord.uci.slice(0, 2)] = "blunder-square-played";
                    hl[blunderActiveRecord.uci.slice(2, 4)] = "blunder-square-played";
                }
                board.setCustomHighlights(hl);
                board.render();
                refreshPositionPanels(board.getFen());
                variationPlyIndex = 0;
                updateVariationExplorerUI();
                const plyBadge = document.getElementById("variationPlyBadge");
                if (plyBadge) plyBadge.textContent = "Played Move";
            });
        }

        if (btnBest) {
            btnBest.addEventListener("click", () => {
                if (!blunderActiveRecord) return;
                if (feedbackEl) feedbackEl.classList.add("d-none");
                applyVariationPly(1);
            });
        }

        if (btnPrev) {
            btnPrev.addEventListener("click", () => {
                applyVariationPly(variationPlyIndex - 1);
            });
        }

        if (btnNext) {
            btnNext.addEventListener("click", () => {
                applyVariationPly(variationPlyIndex + 1);
            });
        }

        if (btnTryMove) {
            btnTryMove.addEventListener("click", () => {
                if (!blunderActiveRecord) return;
                blunderTrainingMode = true;
                board.chess.load(blunderActiveRecord.fenBefore);
                board.clearArrows();
                board.clearCustomHighlights();
                board.setLastMoveUci(null);
                board.render();
                refreshPositionPanels(board.getFen());
                if (feedbackEl) {
                    feedbackEl.classList.remove("d-none");
                    feedbackEl.innerHTML = '<span class="text-primary fw-semibold"><i data-lucide="mouse-pointer" class="lucide-icon me-1"></i>Your turn! Make the move on the board you think is best.</span>';
                }
            });
        }

        if (btnReset) {
            btnReset.addEventListener("click", () => {
                if (!blunderActiveRecord) return;
                blunderTrainingMode = false;
                if (feedbackEl) feedbackEl.classList.add("d-none");
                board.chess.load(blunderActiveRecord.fenAfter);
                board.historyIndex = blunderActiveRecord.plyNumber;
                board.setLastMoveUci(blunderActiveRecord.uci);
                board.clearCustomHighlights();
                board.clearArrows();
                highlightBlunderPositions(blunderActiveRecord);
                board.render();
                refreshPositionPanels(board.getFen());
                variationPlyIndex = 0;
                updateVariationExplorerUI();
            });
        }

        if (btnRefresh) {
            btnRefresh.addEventListener("click", () => {
                if (!blunderActiveRecord) return;
                const loadingEl = document.getElementById("blunderExplanationLoading");
                const textEl = document.getElementById("blunderExplanationText");
                const coachStatusEl = document.getElementById("blunderPanelCoachStatus");
                const engineDepthEl = document.getElementById("blunderPanelEngineDepth");
                const bestEvalEl = document.getElementById("blunderPanelBestEval");
                const cplLossEl = document.getElementById("blunderPanelCplLoss");

                if (loadingEl) loadingEl.classList.remove("d-none");
                if (textEl) textEl.innerHTML = "";

                fetchBlunderExplanationData(blunderActiveRecord, {
                    loadingEl,
                    textEl,
                    coachStatusEl,
                    engineDepthEl,
                    bestEvalEl,
                    cplLossEl
                });
            });
        }
    }

    function handleBlunderTrainingMove(moveEvent) {
        const feedbackEl = document.getElementById("variationTrainingFeedback");
        if (!feedbackEl || !blunderActiveRecord) return;
        feedbackEl.classList.remove("d-none");

        const playedUci = moveEvent.uci;
        const bestUci = blunderActiveRecord.bestMoveUci;
        const bestSan = blunderActiveRecord.bestMoveSan;

        if (playedUci === bestUci || moveEvent.san === bestSan) {
            feedbackEl.innerHTML = `<span class="text-success fw-bold"><i data-lucide="check-circle-2" class="lucide-icon me-1"></i>Outstanding! You found the engine's best move: ${escapeHtml(bestSan || playedUci)}!</span>`;
            board.setArrows([{
                from: playedUci.slice(0, 2),
                to: playedUci.slice(2, 4),
                color: "#26c2a3",
            }]);
        } else {
            feedbackEl.innerHTML = `<span class="text-warning fw-semibold"><i data-lucide="x-circle" class="lucide-icon me-1"></i>You played ${escapeHtml(moveEvent.san)}. Stockfish recommends ${escapeHtml(bestSan || bestUci)}. Click "Try Better Move" to test another try.</span>`;
        }
    }

    function bindReportButton() {
        if (!els.btnViewGameReport) return;
        els.btnViewGameReport.addEventListener("click", () => {
            if (currentGameId) {
                window.location.href = `/report/${currentGameId}`;
                return;
            }
            openLiveReportModal();
        });

        const btnSaveAndOpen = document.getElementById("btnLiveReportSaveAndOpen");
        if (btnSaveAndOpen) {
            btnSaveAndOpen.addEventListener("click", async () => {
                await saveCurrentGame();
                if (currentGameId) {
                    window.location.href = `/report/${currentGameId}`;
                }
            });
        }
    }

    async function openLiveReportModal() {
        const modalEl = document.getElementById("liveReportModal");
        const bodyEl = document.getElementById("liveReportModalBody");
        if (!modalEl || !bodyEl) return;

        const reviewedMoves = moveRecords.filter(m => m.classification);
        if (!reviewedMoves.length) {
            flashStatus(els.saveStatus, "Run a Game Review first to generate the report.", "text-warning");
            return;
        }

        bodyEl.innerHTML = '<div class="text-center py-5"><div class="spinner-border text-primary" role="status"></div><p class="text-muted mt-2">Generating Game Performance Report...</p></div>';
        const bsModal = bootstrap.Modal.getOrCreateInstance(modalEl);
        bsModal.show();

        try {
            const report = await ChessAPI.analyzeGameReport({
                game_info: {
                    title: (els.gameTitleInput && els.gameTitleInput.value) || "Untitled Game",
                    white: "White",
                    black: "Black",
                    result: "*",
                    opening_name: lastKnownOpening ? lastKnownOpening.name : null,
                    eco_code: lastKnownOpening ? lastKnownOpening.eco : null,
                },
                moves: moveRecords.map(m => ({
                    ply_number: m.plyNumber,
                    move_san: m.san,
                    move_uci: m.uci,
                    fen_before: m.fenBefore,
                    fen_after: m.fenAfter,
                    eval_cp_before: m.evalCpBefore !== undefined ? m.evalCpBefore : null,
                    eval_mate_before: m.evalMateBefore !== undefined ? m.evalMateBefore : null,
                    eval_cp: m.evalCp,
                    eval_mate: m.evalMate,
                    best_move_uci: m.bestMoveUci,
                    best_move_san: m.bestMoveSan,
                    classification: m.classification,
                })),
                perspective_side: els.playerSideSelect ? els.playerSideSelect.value : "white",
            });
            renderLiveReport(report, bodyEl);
        } catch (err) {
            bodyEl.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
        }
    }

    function renderLiveReport(report, container) {
        const perf = report.performance || {};
        const wPerf = perf.white || {};
        const bPerf = perf.black || {};
        const wClasses = wPerf.classifications || {};
        const bClasses = bPerf.classifications || {};
        const pSide = els.playerSideSelect ? els.playerSideSelect.value : "white";
        const playerSkills = (perf[pSide] || {}).skills || {};

        const rows = (window.CLASSIFICATION_ORDER || [
            "Brilliant", "Great Move", "Best", "Excellent", "Good",
            "Book Move", "Inaccuracy", "Mistake", "Miss", "Blunder", "Forced Move"
        ]).map((key) => {
            const meta = (window.getClassificationMeta ? window.getClassificationMeta(key) : null) || {
                key, label: key, color: "#94a3b8", icon: "circle"
            };
            return { label: meta.label, key: meta.key, color: meta.color, icon: meta.icon };
        });

        const wAcc = wPerf.accuracy !== null && wPerf.accuracy !== undefined ? `${wPerf.accuracy}%` : "-";
        const bAcc = bPerf.accuracy !== null && bPerf.accuracy !== undefined ? `${bPerf.accuracy}%` : "-";

        const classificationTableRows = rows.map(r => {
            const wVal = wClasses[r.key] || 0;
            const bVal = bClasses[r.key] || 0;
            return `
                <tr style="border-bottom: 1px solid rgba(255,255,255,0.06);">
                    <td class="text-center fw-bold" style="width: 25%; font-size: 0.95rem;">${wVal}</td>
                    <td class="text-center" style="width: 50%;">
                        <span class="badge px-2 py-1" style="background-color: ${r.color}; color: #fff; font-size: 0.8rem; font-weight: 600;">
                            <i data-lucide="${r.icon}" class="lucide-icon me-1"></i>${r.label}
                        </span>
                    </td>
                    <td class="text-center fw-bold" style="width: 25%; font-size: 0.95rem;">${bVal}</td>
                </tr>
            `;
        }).join("");

        container.innerHTML = `
            <div class="row g-3 mb-3">
                <div class="col-12">
                    <div class="card bg-body-tertiary border-secondary p-3">
                        <div class="d-flex justify-content-between align-items-center mb-2 px-3">
                            <div class="text-center">
                                <span class="badge bg-light text-dark fw-bold mb-1">WHITE</span>
                                <div class="fs-1 fw-bold text-success">${wAcc}</div>
                                <div class="small text-muted">ACPL: ${wPerf.acpl ?? '-'}</div>
                            </div>
                            <div class="text-center text-muted fw-bold small text-uppercase">
                                <div>Game Review</div>
                                <div class="text-secondary" style="font-size:0.75rem;">Side-by-side comparison</div>
                            </div>
                            <div class="text-center">
                                <span class="badge bg-dark border text-light fw-bold mb-1">BLACK</span>
                                <div class="fs-1 fw-bold text-info">${bAcc}</div>
                                <div class="small text-muted">ACPL: ${bPerf.acpl ?? '-'}</div>
                            </div>
                        </div>

                        <div class="table-responsive mt-2">
                            <table class="table table-sm table-borderless align-middle mb-0">
                                <tbody>
                                    ${classificationTableRows}
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Skills Breakdown for player -->
            <div class="card bg-body-tertiary border-secondary p-3 mb-3">
                <h6 class="mb-3 text-body d-flex justify-content-between align-items-center">
                    <span><i data-lucide="brain" class="lucide-icon text-info me-2"></i>Performance Skills (${pSide.toUpperCase()})</span>
                    <span class="badge bg-secondary-subtle text-secondary small">Documented Formulas</span>
                </h6>
                <div class="row g-2">
                    <div class="col-6 col-md-3">
                        <div class="p-2 border rounded text-center bg-body-tertiary">
                            <div class="small text-muted">Tactics</div>
                            <div class="fw-bold fs-5 text-warning">${playerSkills.tactics !== undefined ? playerSkills.tactics + '%' : '—'}</div>
                        </div>
                    </div>
                    <div class="col-6 col-md-3">
                        <div class="p-2 border rounded text-center bg-body-tertiary">
                            <div class="small text-muted">Opening</div>
                            <div class="fw-bold fs-5 text-info">${playerSkills.opening !== undefined ? playerSkills.opening + '%' : '—'}</div>
                        </div>
                    </div>
                    <div class="col-6 col-md-3">
                        <div class="p-2 border rounded text-center bg-body-tertiary">
                            <div class="small text-muted">Endgame</div>
                            <div class="fw-bold fs-5 text-success">${playerSkills.endgame !== undefined ? playerSkills.endgame + '%' : '—'}</div>
                        </div>
                    </div>
                    <div class="col-6 col-md-3">
                        <div class="p-2 border rounded text-center bg-body-tertiary">
                            <div class="small text-muted">Consistency</div>
                            <div class="fw-bold fs-5 text-primary">${playerSkills.consistency !== undefined ? playerSkills.consistency + '%' : '—'}</div>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Critical Turning Points -->
            <div class="card panel-card p-3 mb-2">
                <h6 class="mb-2"><i data-lucide="zap" class="lucide-icon text-warning me-1"></i>Critical Turning Points (${(report.critical_moments || []).length})</h6>
                <div class="list-group list-group-flush">
                    ${(report.critical_moments || []).slice(0, 8).map(cm => `
                        <div class="list-group-item bg-transparent d-flex justify-content-between align-items-center px-0 py-2">
                            <div>
                                <span class="badge bg-secondary me-2">Move ${cm.move_number}</span>
                                <strong>${cm.player}:</strong> <span class="fw-bold">${escapeHtml(cm.move_san)}</span>
                                <span class="badge bg-danger ms-2">${escapeHtml(cm.classification)}</span>
                                <span class="badge bg-danger-subtle text-danger ms-1">-${cm.centipawn_loss} cp</span>
                            </div>
                            <span class="text-muted small">Best: <strong class="text-success">${escapeHtml(cm.best_move_san || cm.best_move_uci || '—')}</strong></span>
                        </div>
                    `).join('')}
                </div>
            </div>
        `;
    }


    async function fetchSingleMoveCoach(record, force = false) {
        if (!record || (!force && record.aiComment)) return;
        try {
            const result = await ChessAPI.aiCommentMove({
                move_san: record.san,
                ply_number: record.plyNumber,
                classification: record.classification || "Played Move",
                eval_cp_before: record.evalCpBefore !== undefined ? record.evalCpBefore : null,
                eval_mate_before: record.evalMateBefore !== undefined ? record.evalMateBefore : null,
                eval_cp_after: record.evalCp,
                eval_mate_after: record.evalMate !== undefined ? record.evalMate : null,
                best_move_san: record.bestMoveSan,
                best_move_uci: record.bestMoveUci,
                fen_before: record.fenBefore,
                fen_after: record.fenAfter,
            });
            record.aiComment = result.explanation || result.comment;
            const activePly = board.historyIndex;
            if (activePly > 0 && moveRecords[activePly - 1] === record) {
                showBestMoveCallout(record);
            }
        } catch (err) {
            console.warn("Failed to fetch AI coach for ply", record.plyNumber, err);
            const activePly = board.historyIndex;
            if (activePly > 0 && moveRecords[activePly - 1] === record) {
                const box = document.getElementById("aiMoveAutoLoadingBox");
                if (box) {
                    box.innerHTML = `
                        <div class="d-flex justify-content-between align-items-center">
                            <span class="text-danger small"><i data-lucide="alert-triangle" class="lucide-icon me-1"></i>AI Coach temporarily unavailable.</span>
                            <button id="btnRetrySingleCoach" class="btn btn-sm btn-outline-secondary py-0 px-2 small">Retry</button>
                        </div>
                    `;
                    const retryBtn = document.getElementById("btnRetrySingleCoach");
                    if (retryBtn) {
                        retryBtn.addEventListener("click", () => fetchSingleMoveCoach(record, true));
                    }
                }
            }
        }
    }

    async function startAutoCoaching() {
        if (!window.IS_AUTHENTICATED) return;
        const eligibleMoves = moveRecords.filter((m) => m.san && m.classification);
        if (!eligibleMoves.length) return;

        const uncoached = eligibleMoves.filter((m) => !m.aiComment);
        if (!uncoached.length) return;

        if (isAutoCoachingRunning) return;
        isAutoCoachingRunning = true;

        if (els.aiCoachProgressWrapper) {
            els.aiCoachProgressWrapper.classList.remove("d-none");
            if (els.aiCoachProgressLabel) els.aiCoachProgressLabel.textContent = "AI Coach generating move commentary...";
            if (els.aiCoachProgressCount) els.aiCoachProgressCount.textContent = `0 / ${eligibleMoves.length}`;
            if (els.aiCoachProgressBar) {
                els.aiCoachProgressBar.style.width = "0%";
                els.aiCoachProgressBar.className = "progress-bar bg-primary progress-bar-striped progress-bar-animated";
            }
        }

        const chunkSize = 15;
        const total = eligibleMoves.length;
        let completed = eligibleMoves.length - uncoached.length;

        for (let i = 0; i < uncoached.length; i += chunkSize) {
            const chunk = uncoached.slice(i, i + chunkSize);
            const payloadMoves = chunk.map((m) => ({
                ply_number: m.plyNumber,
                move_san: m.san,
                move_uci: m.uci,
                fen_before: m.fenBefore,
                fen_after: m.fenAfter,
                eval_cp_before: m.evalCpBefore !== undefined ? m.evalCpBefore : null,
                eval_mate_before: m.evalMateBefore !== undefined ? m.evalMateBefore : null,
                eval_cp_after: m.evalCp,
                eval_mate_after: m.evalMate !== undefined ? m.evalMate : null,
                classification: m.classification,
                best_move_san: m.bestMoveSan,
                best_move_uci: m.bestMoveUci,
            }));

            try {
                const res = await ChessAPI.autoCoachGame({
                    moves: payloadMoves,
                    game_id: currentGameId,
                });

                const explanations = (res && res.explanations) ? res.explanations : {};
                chunk.forEach((rec) => {
                    if (explanations[rec.plyNumber]) {
                        rec.aiComment = explanations[rec.plyNumber];
                    }
                });

                completed += chunk.length;
                const pct = Math.min(100, Math.round((completed / total) * 100));

                if (els.aiCoachProgressCount) els.aiCoachProgressCount.textContent = `${completed} / ${total}`;
                if (els.aiCoachProgressBar) els.aiCoachProgressBar.style.width = `${pct}%`;

                const activePly = board.historyIndex;
                if (activePly > 0 && moveRecords[activePly - 1]) {
                    const currentRec = moveRecords[activePly - 1];
                    if (chunk.includes(currentRec)) {
                        showBestMoveCallout(currentRec);
                    }
                }
            } catch (err) {
                console.warn("Auto coaching batch error:", err);
            }
        }

        isAutoCoachingRunning = false;
        if (els.aiCoachProgressLabel) els.aiCoachProgressLabel.textContent = "AI Move Coach commentary ready.";
        if (els.aiCoachProgressBar) {
            els.aiCoachProgressBar.className = "progress-bar bg-success";
            els.aiCoachProgressBar.style.width = "100%";
        }

        setTimeout(() => {
            if (els.aiCoachProgressWrapper) els.aiCoachProgressWrapper.classList.add("d-none");
        }, 3000);
    }

    let currentActiveChip = null;

    function highlightActiveMoveChip() {
        if (currentActiveChip) {
            currentActiveChip.classList.remove("active");
            currentActiveChip = null;
        } else {
            const prevActive = document.querySelector(".move-chip.active");
            if (prevActive) prevActive.classList.remove("active");
        }

        const activePly = board.historyIndex;
        if (activePly <= 0) return;
        const chip = document.querySelector(`.move-chip[data-history-index="${activePly}"]`) ||
            document.querySelector(`.move-chip[data-ply="${activePly}"]`);
        if (chip) {
            chip.classList.add("active");
            currentActiveChip = chip;
            if (els.moveList) {
                const cTop = chip.offsetTop;
                const cBottom = cTop + chip.offsetHeight;
                const pTop = els.moveList.scrollTop;
                const pBottom = pTop + els.moveList.clientHeight;
                if (cTop < pTop) {
                    els.moveList.scrollTop = cTop - 8;
                } else if (cBottom > pBottom) {
                    els.moveList.scrollTop = cBottom - els.moveList.clientHeight + 8;
                }
            }
        }
    }

    function classificationColor(label) {
        return window.classificationColor ? window.classificationColor(label) : "#94a3b8";
    }

    function classificationAbbrev(label) {
        return window.classificationAbbrev ? window.classificationAbbrev(label) : "";
    }

    // ---------------------------------------------------------------
    // Engine analysis (position-level: eval bar + engine lines)
    // ---------------------------------------------------------------

    function scheduleAnalysis(fen) {
        if (analyzeDebounceTimer) clearTimeout(analyzeDebounceTimer);
        els.engineThinking.classList.remove("d-none");
        analyzeDebounceTimer = setTimeout(() => runAnalysis(fen), 250);
    }

    async function runAnalysis(fen) {
        try {
            const result = await ChessAPI.analyze(fen, engineDepth, engineMultiPv);
            if (fen !== board.getFen()) return; // Discard stale analysis if board moved while in-flight
            updateEvalBar(result.engine_lines[0], fen);
            renderEngineLines(result.engine_lines, fen);
            updateOpeningPanel(result.opening);
            updatePositionPanel(result.position_flags, result.material);

            lastAnalyzedFen = fen;
            lastTopLine = result.engine_lines[0] || null;
            resetAiSuggestionUi();
        } catch (err) {
            if (fen !== board.getFen()) return;
            els.engineLines.innerHTML = `<div class="text-danger small p-2">${escapeHtml(err.message)}</div>`;
        } finally {
            if (fen === board.getFen()) {
                els.engineThinking.classList.add("d-none");
            }
        }
    }

    function updateEvalBar(topLine, fen = null) {
        if (!topLine) return;
        const targetFen = fen || (typeof board !== "undefined" && board.getFen ? board.getFen() : null);
        const wrapper = els.evalBarWhite ? els.evalBarWhite.parentElement : null;
        if (wrapper) {
            wrapper.classList.toggle("flipped", Boolean(typeof board !== "undefined" && board && board.flipped));
        }
        const pct = evalBarPercentage(topLine.eval_cp, topLine.eval_mate, 1000, targetFen);
        els.evalBarWhite.style.height = `${pct}%`;
        els.evalBarLabel.textContent = formatEval(topLine.eval_cp, topLine.eval_mate, targetFen);
    }

    function evalBarPercentage(evalCp, evalMate, clamp = 1000, fen = null) {
        if (evalMate !== null && evalMate !== undefined) {
            if (evalMate === 0) {
                const targetFen = fen || (typeof board !== "undefined" && board.getFen ? board.getFen() : null);
                const winner = checkmateWinnerFromFen(targetFen);
                if (winner === "white") return 100;
                if (winner === "black") return 0;
                return 50;
            }
            return evalMate > 0 ? 100 : 0;
        }
        if (evalCp === null || evalCp === undefined) return 50;
        const clamped = Math.max(-clamp, Math.min(clamp, evalCp));
        return 50 + (clamped / clamp) * 50;
    }

    function formatEval(evalCp, evalMate, fen = null) {
        if (evalMate !== null && evalMate !== undefined) {
            if (evalMate === 0) {
                const targetFen = fen || (typeof board !== "undefined" && board.getFen ? board.getFen() : null);
                const winner = checkmateWinnerFromFen(targetFen);
                if (winner === "white") return "1-0";
                if (winner === "black") return "0-1";
                return "Checkmate";
            }
            return `#${evalMate}`;
        }
        if (evalCp === null || evalCp === undefined) return "0.00";
        const pawns = evalCp / 100;
        const sign = pawns > 0 ? "+" : "";
        return `${sign}${pawns.toFixed(2)}`;
    }

    function renderEngineLines(lines, fen) {
        els.engineLines.innerHTML = "";
        lines.forEach((line) => {
            const row = document.createElement("div");
            row.className = "engine-line";

            const pill = document.createElement("span");
            const pct = evalBarPercentage(line.eval_cp, line.eval_mate, 1000, fen);
            pill.className = `eval-pill ${pct >= 50 ? "positive" : "negative"}`;
            pill.textContent = formatEval(line.eval_cp, line.eval_mate, fen);
            row.appendChild(pill);

            const pv = document.createElement("span");
            pv.className = "text-truncate";
            pv.textContent = `${line.multipv_rank}. ${line.pv_san.slice(0, 8).join(" ")}`;
            row.appendChild(pv);

            const depthBadge = document.createElement("span");
            depthBadge.className = "ms-auto text-muted small";
            depthBadge.textContent = `d${line.depth}`;
            row.appendChild(depthBadge);

            els.engineLines.appendChild(row);
        });
    }

    function updateOpeningPanel(opening) {
        lastKnownOpening = opening || null;
        if (!opening || !opening.name) {
            els.openingName.textContent = "Unidentified position";
            els.openingEco.textContent = "";
            return;
        }
        els.openingName.textContent = opening.variation ? `${opening.name} — ${opening.variation}` : opening.name;
        els.openingEco.textContent = opening.eco ? `ECO: ${opening.eco}` : "";
    }

    function updatePositionPanel(flags, material) {
        els.positionTurn.textContent = flags.turn === "white" ? "White to move" : "Black to move";

        const tags = [];
        if (flags.is_checkmate) tags.push('<span class="badge bg-danger">Checkmate</span>');
        else if (flags.is_check) tags.push('<span class="badge bg-warning text-dark">Check</span>');
        if (flags.is_stalemate) tags.push('<span class="badge bg-secondary">Stalemate</span>');
        if (flags.can_claim_threefold_repetition) tags.push('<span class="badge bg-info text-dark">Threefold Repetition</span>');
        if (flags.can_claim_fifty_moves) tags.push('<span class="badge bg-info text-dark">Fifty-Move Rule</span>');
        if (flags.is_insufficient_material) tags.push('<span class="badge bg-secondary">Insufficient Material</span>');
        els.positionFlags.innerHTML = tags.join(" ");

        const diff = material.difference;
        els.materialDiff.textContent = diff === 0 ? "Material is even" : `${diff > 0 ? "White" : "Black"} +${Math.abs(diff)}`;
        els.capturedWhite.textContent = material.white_captured.join(" ") || "—";
        els.capturedBlack.textContent = material.black_captured.join(" ") || "—";
    }

    function refreshPositionPanels(fen) {
        // Lightweight immediate update (before engine responds) using
        // client-side chess.js state already inside `board`.
        highlightActiveMoveChip();
    }

    // ---------------------------------------------------------------
    // Evaluation graph (Chart.js)
    // ---------------------------------------------------------------

    function initEvalChart() {
        const ctx = document.getElementById("evalChart");
        if (!ctx || typeof Chart === "undefined") return;

        const existingChart = Chart.getChart(ctx);
        if (existingChart) {
            existingChart.destroy();
        }
        if (evalChart && evalChart !== existingChart) {
            evalChart.destroy();
        }

        const ct = window.getChessLabChartTheme ? window.getChessLabChartTheme() : {
            grid: "rgba(255, 255, 255, 0.06)", tick: "#94a3b8",
        };
        evalChart = new Chart(ctx, {
            type: "line",
            data: {
                labels: [0],
                datasets: [{
                    label: "Evaluation",
                    data: [0],
                    borderColor: "#22c55e",
                    backgroundColor: "rgba(34, 197, 94, 0.15)",
                    fill: true,
                    tension: 0.25,
                    pointRadius: 2,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    y: {
                        suggestedMin: -5,
                        suggestedMax: 5,
                        title: { display: true, text: "Pawns (White +)", color: ct.tick },
                        grid: { color: ct.grid },
                        ticks: { color: ct.tick },
                    },
                    x: {
                        title: { display: true, text: "Ply", color: ct.tick },
                        grid: { color: ct.grid },
                        ticks: { color: ct.tick },
                    },
                },
                plugins: { legend: { display: false } },
            },
        });
        updateEvalChart();

        window.addEventListener("chesslab:themechange", () => {
            if (!evalChart || !evalChart.options.scales) return;
            const nextCt = window.getChessLabChartTheme ? window.getChessLabChartTheme() : ct;
            ["x", "y"].forEach((axis) => {
                const s = evalChart.options.scales[axis];
                if (!s) return;
                if (s.title) s.title.color = nextCt.tick;
                if (s.ticks) s.ticks.color = nextCt.tick;
                if (s.grid) s.grid.color = nextCt.grid;
            });
            evalChart.update("none");
        });
    }

    function updateEvalChart() {
        if (!evalChart) return;
        const isFlipped = Boolean(typeof board !== "undefined" && board && board.flipped);
        const labels = [0];
        const data = [0];

        moveRecords.forEach((m) => {
            labels.push(m.plyNumber);
            let value = 0;
            if (m.evalMate !== null && m.evalMate !== undefined) {
                if (m.evalMate === 0) {
                    const winner = checkmateWinnerFromFen(m.fenAfter);
                    if (winner === "white") {
                        value = 8;
                    } else if (winner === "black") {
                        value = -8;
                    } else {
                        value = isWhiteMoveFromRecord(m) ? 8 : -8;
                    }
                } else {
                    value = m.evalMate > 0 ? 8 : -8;
                }
            } else {
                value = (m.evalCp || 0) / 100;
            }
            if (isFlipped) {
                value = -value;
            }
            data.push(value);
        });

        if (evalChart.options && evalChart.options.scales && evalChart.options.scales.y && evalChart.options.scales.y.title) {
            evalChart.options.scales.y.title.text = isFlipped ? "Pawns (Black +)" : "Pawns (White +)";
        }
        evalChart.data.labels = labels;
        evalChart.data.datasets[0].data = data;
        evalChart.update();
    }

    function appendEvalChartPoint(ply, evalCp, evalMate) {
        if (!evalChart) return;
        updateEvalChart();
    }

    function resetEvalChart() {
        if (!evalChart) return;
        evalChart.data.labels = [0];
        evalChart.data.datasets[0].data = [0];
        evalChart.update();
    }


    // ---------------------------------------------------------------
    // AI Game Summary
    // ---------------------------------------------------------------

    // ---------------------------------------------------------------
    // AI move suggestion (short one-line narration of the engine's top
    // move for the CURRENT, not-yet-played position, shown above the board)
    // ---------------------------------------------------------------

    function bindAiSuggestion() {
        if (els.btnGetAiSuggestion) {
            els.btnGetAiSuggestion.addEventListener("click", () => fetchAiSuggestion());
        }
        if (els.btnRefreshAiSuggestion) {
            els.btnRefreshAiSuggestion.addEventListener("click", () => fetchAiSuggestion(true));
        }
    }

    function resetAiSuggestionUi() {
        if (els.aiSuggestionBox) els.aiSuggestionBox.classList.add("d-none");
        if (els.aiSuggestionPrompt) els.aiSuggestionPrompt.classList.remove("d-none");
        aiSuggestionCacheFen = null;
    }

    async function fetchAiSuggestion(forceRefresh = false) {
        if (!els.aiSuggestionBox || !els.aiSuggestionText) return;
        if (!lastAnalyzedFen || !lastTopLine || !lastTopLine.pv_san || !lastTopLine.pv_san.length) {
            return;
        }
        if (!forceRefresh && aiSuggestionCacheFen === lastAnalyzedFen) {
            els.aiSuggestionBox.classList.remove("d-none");
            if (els.aiSuggestionPrompt) els.aiSuggestionPrompt.classList.add("d-none");
            return;
        }

        const fen = lastAnalyzedFen;
        const topLine = lastTopLine;
        const turn = fen.split(" ")[1] === "b" ? "black" : "white";

        els.aiSuggestionBox.classList.remove("d-none");
        if (els.aiSuggestionPrompt) els.aiSuggestionPrompt.classList.add("d-none");
        els.aiSuggestionText.innerHTML = '<i data-lucide="loader-2" class="lucide-icon lucide-spin me-1"></i>Thinking about this position...';

        try {
            const result = await ChessAPI.aiSuggestMove({
                fen,
                best_move_san: topLine.pv_san[0],
                turn,
                eval_cp: topLine.eval_cp,
                eval_mate: topLine.eval_mate,
            });
            // Only apply if the position hasn't changed while we were waiting.
            if (fen === lastAnalyzedFen) {
                els.aiSuggestionText.textContent = result.suggestion;
                aiSuggestionCacheFen = fen;
            }
        } catch (err) {
            els.aiSuggestionText.textContent = err.message;
        }
    }

    function bindAiSummary() {
        if (!els.aiSummarizeBtn) return; // not present for anonymous visitors

        els.aiSummarizeBtn.addEventListener("click", async () => {
            const reviewedMoves = moveRecords.filter((m) => m.classification);
            if (!reviewedMoves.length) {
                setAiStatus("Run a Game Review first so there's something to summarize.", "text-warning");
                return;
            }

            const playerSide = els.playerSideSelect ? els.playerSideSelect.value : "white";
            els.aiSummarizeBtn.disabled = true;
            const originalText = els.aiSummarizeBtn.innerHTML;
            els.aiSummarizeBtn.innerHTML = '<i data-lucide="loader-2" class="lucide-icon lucide-spin me-1"></i>Thinking...';
            setAiStatus("Asking the AI coach for a recap...", "text-muted");
            els.aiSummaryOutput.innerHTML = "";

            try {
                const result = await ChessAPI.aiSummarizeGame({
                    moves: moveRecords.map((m) => ({
                        ply_number: m.plyNumber, move_san: m.san, classification: m.classification,
                        eval_cp: m.evalCp, eval_mate: m.evalMate, best_move_san: m.bestMoveSan,
                    })),
                    player_side: playerSide,
                    opening: lastKnownOpening,
                });
                renderAiSummary(result);
                setAiStatus("", "");
            } catch (err) {
                setAiStatus(err.message, "text-danger");
            } finally {
                els.aiSummarizeBtn.disabled = false;
                els.aiSummarizeBtn.innerHTML = originalText;
            }
        });
    }

    function renderAiSummary(result) {
        if (!els.aiSummaryOutput) return;
        const paragraphs = result.summary
            .split(/\n{2,}/)
            .map((p) => `<p>${escapeHtml(p.trim())}</p>`)
            .join("");

        const counts = result.stats.classification_counts || {};
        const badges = Object.entries(counts)
            .map(([label, count]) => `<span class="classification-badge me-1" style="background-color:${classificationColor(label)};">${escapeHtml(label)}: ${count}</span>`)
            .join(" ");

        els.aiSummaryOutput.innerHTML = `
            <div class="mb-2">${badges}</div>
            <div class="ai-summary-text">${paragraphs}</div>
        `;
    }

    function setAiStatus(message, cssClass) {
        if (!els.aiSummaryStatus) return;
        els.aiSummaryStatus.textContent = message;
        els.aiSummaryStatus.className = `small ${cssClass}`;
    }

    // ---------------------------------------------------------------
    // Import / export (PGN, FEN)
    // ---------------------------------------------------------------

    function bindImportExport() {
        document.getElementById("btnLoadFen").addEventListener("click", async () => {
            const fen = els.fenInput.value.trim();
            if (!fen) return;
            try {
                const result = await ChessAPI.loadFen(fen);
                board.loadFen(result.fen);
                moveRecords = [];
                renderMoveList();
                resetEvalChart();
                refreshPositionPanels(result.fen);
                scheduleAnalysis(result.fen);
                flashStatus(els.saveStatus, "Position loaded.", "text-success");
            } catch (err) {
                flashStatus(els.saveStatus, err.message, "text-danger");
            }
        });

        document.getElementById("btnLoadPgn").addEventListener("click", async () => {
            const pgn = els.pgnInput.value.trim();
            if (!pgn) return;
            try {
                await loadGameFromPgn(pgn);
                flashStatus(els.saveStatus, "PGN imported successfully.", "text-success");
            } catch (err) {
                flashStatus(els.saveStatus, err.message, "text-danger");
            }
        });

        const exportBtn = document.getElementById("btnExportPgn");
        if (exportBtn) {
            exportBtn.addEventListener("click", async () => {
                if (!currentGameId) {
                    flashStatus(els.saveStatus, "Save the game first to export PGN.", "text-warning");
                    return;
                }
                try {
                    const result = await ChessAPI.exportPgn(currentGameId);
                    await navigator.clipboard.writeText(result.pgn);
                    flashStatus(els.saveStatus, "PGN copied to clipboard.", "text-success");
                } catch (err) {
                    flashStatus(els.saveStatus, err.message, "text-danger");
                }
            });
        }

        const reviewBtn = document.getElementById("btnRunGameReview");
        if (reviewBtn) {
            reviewBtn.addEventListener("click", runGameReview);
        }
    }

    /**
     * Parse a PGN string via the backend and load it onto the board,
     * replacing any current game. Shared by the manual "Import PGN" button
     * and the Chess.com import panel (chesscom.js).
     */
    async function loadGameFromPgn(pgnText) {
        const parsed = await ChessAPI.loadPgn(pgnText);
        board.loadFen(parsed.initial_fen);
        board.clearArrows();
        if (els.bestMoveCallout) els.bestMoveCallout.innerHTML = "";
        moveRecords = [];
        resetEvalChart();
        currentGameId = null;
        currentGameHeaders = parsed.headers || {};

        if (els.gameTitleInput) {
            if (currentGameHeaders.White && currentGameHeaders.Black && currentGameHeaders.White !== "White") {
                els.gameTitleInput.value = `${currentGameHeaders.White} vs ${currentGameHeaders.Black}`;
            }
        }

        for (const move of parsed.moves) {
            const success = board.chess.move(move.move_san);
            if (!success) break;
            board._pushHistory();
            moveRecords.push({
                plyNumber: move.ply_number, san: move.move_san, uci: move.move_uci,
                fenBefore: move.fen_before, fenAfter: move.fen_after,
                classification: null, evalCpBefore: null, evalMateBefore: null,
                evalCp: null, evalMate: null,
                bestMoveUci: null, bestMoveSan: null,
            });
        }
        board.lastMove = moveRecords.length
            ? { from: moveRecords[moveRecords.length - 1].uci.slice(0, 2), to: moveRecords[moveRecords.length - 1].uci.slice(2, 4) }
            : null;
        board.render();
        renderMoveList();
        updateOpeningPanel(parsed.opening);
        refreshPositionPanels(board.getFen());
        scheduleAnalysis(board.getFen());
        applyAutoOrientation();
        updateNameplates();
        return parsed;
    }

    /**
     * Sequentially analyze every move in the currently loaded game with
     * Stockfish -- a full "Game Review" pass, similar in spirit to the
     * automated review features on popular chess sites. Populates move
     * classifications, the evaluation graph, and best-move alternatives for
     * every ply, one at a time (so the UI updates progressively rather than
     * waiting for the whole game to finish).
     */
    async function runGameReview() {
        if (!moveRecords.length) {
            flashStatus(els.saveStatus, "Load a game first (PGN or Chess.com import).", "text-warning");
            return;
        }

        const reviewBtn = document.getElementById("btnRunGameReview");
        if (reviewBtn) reviewBtn.disabled = true;
        if (els.reviewProgressWrapper) els.reviewProgressWrapper.classList.remove("d-none");
        resetEvalChart();

        const movesPayload = moveRecords.map((r) => ({ fen_before: r.fenBefore, move_uci: r.uci }));

        try {
            if (els.reviewProgressLabel) els.reviewProgressLabel.textContent = "Analyzing game moves with Stockfish...";
            if (els.reviewProgressBar) els.reviewProgressBar.style.width = "40%";

            const batchResult = await ChessAPI.analyzeGameBatch(movesPayload, engineDepth);
            const analyzedMoves = (batchResult && batchResult.analyzed_moves) ? batchResult.analyzed_moves : [];

            const resultMap = new Map();
            analyzedMoves.forEach((res) => {
                if (res.ply_number) resultMap.set(res.ply_number, res);
            });

            moveRecords.forEach((record) => {
                const res = resultMap.get(record.plyNumber);
                if (res) {
                    record.classification = res.classification;
                    record.evalCpBefore = res.eval_cp_before;
                    record.evalMateBefore = res.eval_mate_before;
                    record.evalCp = res.eval_cp_after;
                    record.evalMate = res.eval_mate_after;
                    record.bestMoveUci = res.best_move_uci;
                    record.bestMoveSan = res.best_move_san;
                }
            });

            if (els.reviewProgressBar) els.reviewProgressBar.style.width = "100%";
        } catch (err) {
            console.warn("Batch analysis failed, using sequential pass:", err);
            for (let i = 0; i < moveRecords.length; i++) {
                const record = moveRecords[i];
                if (els.reviewProgressBar) {
                    const pct = Math.round(((i + 1) / moveRecords.length) * 100);
                    els.reviewProgressBar.style.width = `${pct}%`;
                    els.reviewProgressBar.setAttribute("aria-valuenow", pct);
                }
                if (els.reviewProgressLabel) {
                    els.reviewProgressLabel.textContent = `Reviewing move ${i + 1} of ${moveRecords.length}...`;
                }

                try {
                    const prevRecord = i > 0 ? moveRecords[i - 1] : null;
                    const opts = {
                        prev_opp_delta_w: prevRecord && prevRecord.deltaW !== undefined ? prevRecord.deltaW : null,
                        allow_book: prevRecord ? prevRecord.classification === "Book Move" : true,
                    };
                    // eslint-disable-next-line no-await-in-loop
                    const result = await ChessAPI.analyzeMove(record.fenBefore, record.uci, engineDepth, opts);
                    record.classification = result.classification;
                    record.deltaW = result.delta_w;
                    record.evalCpBefore = result.eval_cp_before;
                    record.evalMateBefore = result.eval_mate_before;
                    record.evalCp = result.eval_cp_after;
                    record.evalMate = result.eval_mate_after;
                    record.bestMoveUci = result.best_move_uci;
                    record.bestMoveSan = result.best_move_san;
                } catch (subErr) {
                    console.warn(`Game review failed at ply ${record.plyNumber}:`, subErr);
                }
            }
        }

        renderMoveList();
        updateEvalChart();
        if (els.btnViewGameReport) els.btnViewGameReport.classList.remove("d-none");

        if (reviewBtn) reviewBtn.disabled = false;
        if (els.reviewProgressLabel) els.reviewProgressLabel.textContent = "Game review complete.";
        setTimeout(() => {
            if (els.reviewProgressWrapper) els.reviewProgressWrapper.classList.add("d-none");
        }, 2000);

        flashStatus(els.saveStatus, "Game review complete. Generating AI coaching for all moves...", "text-success");

        if (window.IS_AUTHENTICATED) {
            saveCurrentGame();
        }

        // Automatically trigger AI coaching for every move in background:
        startAutoCoaching();
    }

    // Expose for the Chess.com import panel (chesscom.js) to call into.
    window.ChessLabAnalysis = {
        loadGameFromPgn,
        runGameReview,
    };

    function loadMoveRecordsFromServer(serverMoves, headers, title, gameId) {
        board.reset();
        moveRecords = [];
        if (headers) currentGameHeaders = headers;
        if (title && els.gameTitleInput) els.gameTitleInput.value = title;
        if (gameId) currentGameId = gameId;

        for (const m of serverMoves) {
            const success = board.chess.move(m.move_san);
            if (success) {
                board._pushHistory();
            }
            let aiComm = m.ai_commentary;
            if (typeof aiComm === "string") {
                try { aiComm = JSON.parse(aiComm); } catch (e) {}
            }
            moveRecords.push({
                plyNumber: m.ply_number, san: m.move_san, uci: m.move_uci,
                fenBefore: m.fen_before, fenAfter: m.fen_after,
                classification: m.classification,
                evalCpBefore: m.eval_cp_before !== undefined ? m.eval_cp_before : null,
                evalMateBefore: m.eval_mate_before !== undefined ? m.eval_mate_before : null,
                evalCp: m.eval_cp, evalMate: m.eval_mate,
                bestMoveUci: m.best_move_uci,
                bestMoveSan: m.best_move_san || null,
                aiComment: aiComm || null,
            });
        }
        if (moveRecords.length > 0) {
            const lastRec = moveRecords[moveRecords.length - 1];
            board.setLastMoveUci(lastRec.uci);
        }
        renderMoveList();
        updateEvalChart();
        if (els.btnViewGameReport && moveRecords.length > 0) {
            els.btnViewGameReport.classList.remove("d-none");
        }
    }


    let isSavingGame = false;

    async function saveCurrentGame() {
        if (!window.IS_AUTHENTICATED) {
            flashStatus(els.saveStatus, "Log in to save games.", "text-warning");
            return;
        }

        if (isSavingGame) return;
        isSavingGame = true;

        const headers = Object.assign(
            { White: "White", Black: "Black", Result: "*" },
            currentGameHeaders || {}
        );
        let title = (els.gameTitleInput && els.gameTitleInput.value) || "";
        if (!title || title === "Untitled Game") {
            if (headers.White && headers.Black && headers.White !== "White") {
                title = `${headers.White} vs ${headers.Black}`;
                if (els.gameTitleInput) els.gameTitleInput.value = title;
            } else {
                title = "Untitled Game";
            }
        }

        const payload = {
            title: title,
            headers: headers,
            initial_fen: config.initialFen || "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            owner_side: els.playerSideSelect ? els.playerSideSelect.value : null,
            moves: moveRecords.map((m, idx) => ({
                ply_number: m.plyNumber || (idx + 1),
                move_san: m.san || m.move_san || "",
                move_uci: m.uci || m.move_uci || "",
                fen_before: m.fenBefore || m.fen_before || "",
                fen_after: m.fenAfter || m.fen_after || "",
                eval_cp_before: m.evalCpBefore !== undefined ? m.evalCpBefore : null,
                eval_mate_before: m.evalMateBefore !== undefined ? m.evalMateBefore : null,
                eval_cp: m.evalCp !== undefined ? m.evalCp : null,
                eval_mate: m.evalMate !== undefined ? m.evalMate : null,
                classification: m.classification || null,
                best_move_uci: m.bestMoveUci || null,
                ai_commentary: m.aiComment || null,
            })),
            game_id: currentGameId,
        };
        try {
            const result = await ChessAPI.saveGame(payload);
            currentGameId = result.game_id;
            flashStatus(els.saveStatus, "Game saved.", "text-success");
        } catch (err) {
            flashStatus(els.saveStatus, err.message, "text-danger");
        } finally {
            isSavingGame = false;
        }
    }

    function flashStatus(el, message, cssClass) {
        if (!el) return;
        el.textContent = message;
        el.className = `small ${cssClass}`;
        if (window.AppMotion && typeof window.AppMotion.pulseSuccess === "function") {
            window.AppMotion.pulseSuccess(el);
        }
        setTimeout(() => { el.textContent = ""; }, 3500);
    }

    function escapeHtml(str) {
        const div = document.createElement("div");
        div.textContent = str;
        return div.innerHTML;
    }

    document.addEventListener("DOMContentLoaded", init);
})();
