/**
 * Game Performance Report Controller (report.js)
 * =============================================
 * Handles rendering the Chess.com-inspired side-by-side White vs Black Game Review table,
 * Skills assessment meters, interactive classification filtering, Chart.js phase graph,
 * evaluation graph, critical turning points, move-by-move list, and AI coaching recap.
 */

(function () {
    const root = document.getElementById("reportRoot");
    if (!root) return;
    const gameId = parseInt(root.dataset.gameId, 10);

    let reportData = null;
    let fullGameData = null;
    let currentSide = "white"; // 'white' or 'black'
    let phaseChart = null;
    let evalChart = null;
    let evalPov = "white";
    let activeClassificationFilter = null;

    const CLASSIFICATION_COLORS = new Proxy({}, {
        get(_t, prop) {
            return window.classificationColor ? window.classificationColor(String(prop)) : "#94a3b8";
        },
    });

    const CLASSIFICATION_ABBREV = new Proxy({}, {
        get(_t, prop) {
            return window.classificationAbbrev ? window.classificationAbbrev(String(prop)) : "";
        },
    });

    async function init() {
        try {
            reportData = await ChessAPI.getPerformanceReport(gameId);
            currentSide = (reportData.game_info.perspective_side || "white").toLowerCase();
            if (currentSide !== "white" && currentSide !== "black") currentSide = "white";

            // Fetch full game moves for evaluation curve and move-by-move review
            try {
                fullGameData = await ChessAPI.getGame(gameId);
            } catch (e) {
                console.warn("Could not fetch full game details for move table:", e);
            }

            document.getElementById("reportLoadingSpinner").classList.add("d-none");
            document.getElementById("reportContent").classList.remove("d-none");

            setupPerspectiveButtons();
            setupClassificationRowClicks();
            setupUnanalyzedReview();
            renderAll();
            setupAiSummary();

            const urlParams = new URLSearchParams(window.location.search);
            if ((urlParams.get("auto_review") === "1" || urlParams.get("analyze") === "1") && reportData.game_info && !reportData.game_info.is_analyzed) {
                const btn = document.getElementById("btnRunReviewFromReport");
                if (btn) btn.click();
            }
        } catch (err) {
            document.getElementById("reportLoadingSpinner").innerHTML = `
                <div class="alert alert-danger mx-auto d-flex align-items-center" style="max-width: 500px;">
                    <i data-lucide="alert-triangle" class="me-2 text-danger"></i>
                    <span>Failed to load game performance report: ${escapeHtml(err.message)}</span>
                </div>
            `;
            if (window.refreshLucideIcons) window.refreshLucideIcons();
        }
    }

    function setupPerspectiveButtons() {
        const btnWhite = document.getElementById("btnSideWhite");
        const btnBlack = document.getElementById("btnSideBlack");

        function updateBtnStyles() {
            if (currentSide === "white") {
                btnWhite.className = "btn btn-primary";
                btnBlack.className = "btn btn-outline-primary";
            } else {
                btnWhite.className = "btn btn-outline-primary";
                btnBlack.className = "btn btn-primary";
            }
        }

        btnWhite.addEventListener("click", () => {
            currentSide = "white";
            updateBtnStyles();
            renderSkillsSection();
            renderPhaseSection();
            renderMoveReviewTable();
        });

        btnBlack.addEventListener("click", () => {
            currentSide = "black";
            updateBtnStyles();
            renderSkillsSection();
            renderPhaseSection();
            renderMoveReviewTable();
        });

        updateBtnStyles();

        // Eval POV buttons
        const btnEvalW = document.getElementById("btnEvalPerspWhite");
        const btnEvalB = document.getElementById("btnEvalPerspBlack");
        if (btnEvalW && btnEvalB) {
            btnEvalW.addEventListener("click", () => {
                evalPov = "white";
                btnEvalW.classList.add("active");
                btnEvalB.classList.remove("active");
                renderEvalChart();
            });
            btnEvalB.addEventListener("click", () => {
                evalPov = "black";
                btnEvalB.classList.add("active");
                btnEvalW.classList.remove("active");
                renderEvalChart();
            });
        }

        // Reset filter button
        const btnResetFilter = document.getElementById("btnResetMoveFilter");
        if (btnResetFilter) {
            btnResetFilter.addEventListener("click", () => {
                activeClassificationFilter = null;
                btnResetFilter.classList.add("d-none");
                const notice = document.getElementById("filteredMovesNotice");
                if (notice) notice.textContent = "";
                renderMoveReviewTable();
            });
        }
    }

    function setupClassificationRowClicks() {
        const rows = document.querySelectorAll(".review-table tr.clickable-row");
        rows.forEach((row) => {
            row.addEventListener("click", () => {
                const classification = row.dataset.classification;
                if (!classification) return;

                activeClassificationFilter = classification;
                const notice = document.getElementById("filteredMovesNotice");
                if (notice) {
                    notice.innerHTML = `<span class="badge bg-primary">Filtered: ${escapeHtml(classification)}</span>`;
                }
                const btnResetFilter = document.getElementById("btnResetMoveFilter");
                if (btnResetFilter) btnResetFilter.classList.remove("d-none");

                // Expand Move-by-Move accordion section and scroll to it
                const collapseMoves = document.getElementById("collapseMoves");
                if (collapseMoves && window.bootstrap) {
                    const bsCollapse = bootstrap.Collapse.getOrCreateInstance(collapseMoves, { toggle: false });
                    bsCollapse.show();
                }

                renderMoveReviewTable();
                collapseMoves.scrollIntoView({ behavior: "smooth", block: "start" });
            });
        });
    }

    function setupUnanalyzedReview() {
        const unanalyzedBanner = document.getElementById("unanalyzedBanner");
        const btnRunReview = document.getElementById("btnRunReviewFromReport");
        const reviewProgress = document.getElementById("reportReviewProgress");

        function updateUnanalyzedState() {
            const isAnalyzed = reportData && reportData.game_info && reportData.game_info.is_analyzed;
            if (!isAnalyzed) {
                if (unanalyzedBanner) unanalyzedBanner.classList.remove("d-none");
            } else {
                if (unanalyzedBanner) unanalyzedBanner.classList.add("d-none");
            }
        }

        updateUnanalyzedState();

        if (btnRunReview) {
            btnRunReview.addEventListener("click", async () => {
                btnRunReview.disabled = true;
                btnRunReview.innerHTML = '<i data-lucide="loader-2" class="lucide-spin me-1"></i>Analyzing Game...';
                if (window.refreshLucideIcons) window.refreshLucideIcons();
                if (reviewProgress) reviewProgress.classList.remove("d-none");
                try {
                    const res = await ChessAPI.runGameReview(gameId, 12);
                    reportData = res.data || res;
                    try {
                        fullGameData = await ChessAPI.getGame(gameId);
                    } catch (e) {
                        console.warn("Could not refetch game:", e);
                    }
                    if (reviewProgress) reviewProgress.classList.add("d-none");
                    updateUnanalyzedState();
                    renderAll();
                } catch (err) {
                    alert(`Stockfish Game Review failed: ${err.message}`);
                    btnRunReview.disabled = false;
                    btnRunReview.innerHTML = '<i data-lucide="play" class="me-1"></i>Run Stockfish Game Review Now';
                    if (window.refreshLucideIcons) window.refreshLucideIcons();
                    if (reviewProgress) reviewProgress.classList.add("d-none");
                }
            });
        }
    }

    function renderAll() {
        if (!reportData) return;

        // 1. Render Side-by-Side Comparison Table
        renderComparisonTable();

        // 2. Render Skills Assessment Section
        renderSkillsSection();

        // 3. Render Phase Breakdown
        renderPhaseSection();

        // 4. Render Critical Moments
        renderCriticalMoments(reportData.critical_moments || []);

        // 5. Render Evaluation Graph
        renderEvalChart();

        // 6. Render Move-by-Move Review List
        renderMoveReviewTable();

        if (window.refreshLucideIcons) window.refreshLucideIcons();
    }

    function renderComparisonTable() {
        const whitePerf = (reportData.performance && reportData.performance.white) || {};
        const blackPerf = (reportData.performance && reportData.performance.black) || {};
        const whiteClasses = whitePerf.classifications || {};
        const blackClasses = blackPerf.classifications || {};

        // Player names in headers
        const thWhite = document.getElementById("thWhitePlayer");
        const thBlack = document.getElementById("thBlackPlayer");
        if (thWhite) {
            thWhite.innerHTML = `<i data-lucide="circle" class="text-body me-1" style="width:0.75rem; height:0.75rem;"></i>${escapeHtml(reportData.game_info.white || "White")}`;
        }
        if (thBlack) {
            thBlack.innerHTML = `<i data-lucide="circle-dot" class="text-secondary me-1" style="width:0.75rem; height:0.75rem;"></i>${escapeHtml(reportData.game_info.black || "Black")}`;
        }

        // Total moves badge
        const totalBadge = document.getElementById("reviewTotalMovesBadge");
        if (totalBadge) {
            totalBadge.textContent = `${reportData.game_info.total_moves || 0} Moves (${reportData.game_info.total_plies || 0} Plies)`;
        }

        // Accuracies
        const tableAccWhite = document.getElementById("tableAccWhite");
        const tableAccBlack = document.getElementById("tableAccBlack");
        if (tableAccWhite) {
            tableAccWhite.textContent = whitePerf.accuracy !== null && whitePerf.accuracy !== undefined ? `${whitePerf.accuracy}%` : "-";
        }
        if (tableAccBlack) {
            tableAccBlack.textContent = blackPerf.accuracy !== null && blackPerf.accuracy !== undefined ? `${blackPerf.accuracy}%` : "-";
        }

        // Classification counts
        const setRow = (whiteId, blackId, key) => {
            const wEl = document.getElementById(whiteId);
            const bEl = document.getElementById(blackId);
            const wVal = whiteClasses[key] || 0;
            const bVal = blackClasses[key] || 0;
            if (wEl) wEl.textContent = wVal;
            if (bEl) bEl.textContent = bVal;
        };

        // Style classification table badges & count colors from shared CLASSIFICATION_META
        document.querySelectorAll("tr.clickable-row[data-classification]").forEach((row) => {
            const key = row.dataset.classification;
            const meta = window.getClassificationMeta ? window.getClassificationMeta(key) : null;
            if (!meta) return;
            const badge = row.querySelector(".classification-icon-badge");
            if (badge) {
                badge.innerHTML = meta.svg ? meta.svg : escapeHtml(meta.symbol);
                badge.style.backgroundColor = meta.color;
                badge.style.color = meta.textColor || "#ffffff";
            }
            const tds = row.querySelectorAll("td.text-end");
            tds.forEach((td) => { td.style.color = meta.color; });
        });

        setRow("countWhiteBrilliant", "countBlackBrilliant", "Brilliant");
        setRow("countWhiteGreat", "countBlackGreat", "Great Move");
        setRow("countWhiteBest", "countBlackBest", "Best");
        setRow("countWhiteExcellent", "countBlackExcellent", "Excellent");
        setRow("countWhiteGood", "countBlackGood", "Good");
        setRow("countWhiteBook", "countBlackBook", "Book Move");
        setRow("countWhiteInaccuracy", "countBlackInaccuracy", "Inaccuracy");
        setRow("countWhiteMistake", "countBlackMistake", "Mistake");
        setRow("countWhiteMissedWin", "countBlackMissedWin", "Miss");
        setRow("countWhiteBlunder", "countBlackBlunder", "Blunder");
        setRow("countWhiteForced", "countBlackForced", "Forced Move");
    }

    function renderSkillsSection() {
        const perf = (reportData.performance && reportData.performance[currentSide]) || {};
        const skills = perf.skills || {};

        const badge = document.getElementById("skillsPerspectiveBadge");
        if (badge) {
            const playerName = currentSide === "white" ? reportData.game_info.white : reportData.game_info.black;
            badge.textContent = `${playerName} (${capitalize(currentSide)})`;
        }

        const setSkill = (valId, barId, score) => {
            const valEl = document.getElementById(valId);
            const barEl = document.getElementById(barId);
            if (valEl) valEl.textContent = score !== null && score !== undefined ? `${score}%` : "N/A";
            if (barEl) barEl.style.width = score !== null && score !== undefined ? `${Math.max(0, Math.min(100, score))}%` : "0%";
        };

        setSkill("skillTacticsVal", "skillTacticsBar", skills.tactics);
        setSkill("skillOpeningVal", "skillOpeningBar", skills.opening);
        setSkill("skillEndgameVal", "skillEndgameBar", skills.endgame);
        setSkill("skillAccuracyVal", "skillAccuracyBar", skills.accuracy);
        setSkill("skillConsistencyVal", "skillConsistencyBar", skills.consistency);

        const summaryEl = document.getElementById("skillsSummaryText");
        const practiceEl = document.getElementById("skillsPracticeText");
        if (summaryEl) summaryEl.textContent = skills.summary || "Complete game analysis to view skill assessment.";
        if (practiceEl) practiceEl.textContent = skills.practice_area || "";
    }

    function renderPhaseSection() {
        const perf = (reportData.performance && reportData.performance[currentSide]) || {};
        const phaseMetrics = perf.phase_metrics || {};

        // Phase Table
        const tbody = document.getElementById("phaseTableBody");
        if (tbody) {
            tbody.innerHTML = "";
            ["opening", "middlegame", "endgame"].forEach((phaseKey) => {
                const m = phaseMetrics[phaseKey] || {
                    moves_analyzed: 0, accuracy: null, avg_cpl: null,
                    best_moves: 0, inaccuracies: 0, mistakes: 0, blunders: 0
                };
                const accText = m.accuracy !== null && m.accuracy !== undefined ? `<strong>${m.accuracy}%</strong>` : '<span class="text-muted">—</span>';
                const tr = document.createElement("tr");
                tr.innerHTML = `
                    <td><strong class="text-capitalize text-body">${phaseKey}</strong></td>
                    <td><span class="badge bg-secondary-subtle text-body">${m.moves_analyzed}</span></td>
                    <td>${accText}</td>
                    <td><span class="text-success">${m.best_moves}</span></td>
                    <td><span class="text-warning">${m.inaccuracies}</span></td>
                    <td><span style="color:#f28c28;">${m.mistakes}</span></td>
                    <td><span class="text-danger">${m.blunders}</span></td>
                `;
                tbody.appendChild(tr);
            });
        }

        // Phase Chart
        const canvas = document.getElementById("phaseChart");
        if (!canvas || typeof Chart === "undefined") return;

        const labels = ["Opening", "Middlegame", "Endgame"];
        const accuracies = [
            (phaseMetrics.opening && phaseMetrics.opening.accuracy) || 0,
            (phaseMetrics.middlegame && phaseMetrics.middlegame.accuracy) || 0,
            (phaseMetrics.endgame && phaseMetrics.endgame.accuracy) || 0,
        ];

        const ct = window.getChessLabChartTheme ? window.getChessLabChartTheme() : {
            grid: "rgba(255, 255, 255, 0.06)", tick: "#94a3b8",
        };
        if (phaseChart) {
            phaseChart.data.datasets[0].data = accuracies;
            if (phaseChart.options.scales?.y) {
                phaseChart.options.scales.y.title.color = ct.tick;
                phaseChart.options.scales.y.grid.color = ct.grid;
                phaseChart.options.scales.y.ticks.color = ct.tick;
            }
            if (phaseChart.options.scales?.x?.ticks) {
                phaseChart.options.scales.x.ticks.color = ct.tick;
            }
            phaseChart.update();
        } else {
            phaseChart = new Chart(canvas, {
                type: "bar",
                data: {
                    labels: labels,
                    datasets: [{
                        label: `${capitalize(currentSide)} Accuracy %`,
                        data: accuracies,
                        backgroundColor: ["#22c55e", "#0ea5e9", "#eab308"],
                        borderRadius: 6,
                    }],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        y: {
                            min: 0,
                            max: 100,
                            title: { display: true, text: "Accuracy (%)", color: ct.tick },
                            grid: { color: ct.grid },
                            ticks: { color: ct.tick },
                        },
                        x: {
                            grid: { display: false },
                            ticks: { color: ct.tick },
                        },
                    },
                    plugins: {
                        legend: { display: false }
                    }
                }
            });
        }
    }

    function renderCriticalMoments(moments) {
        const countBadge = document.getElementById("criticalMomentsCountBadge");
        const container = document.getElementById("criticalMomentsList");
        if (countBadge) countBadge.textContent = `${moments.length} Moment${moments.length === 1 ? '' : 's'}`;
        if (!container) return;

        container.innerHTML = "";

        if (!moments.length) {
            container.innerHTML = '<p class="text-muted small mb-0 p-2">No drastic turning points or severe blunders detected.</p>';
            return;
        }

        moments.forEach((item) => {
            const el = document.createElement("div");
            el.className = "critical-moment-card";

            const classColor = CLASSIFICATION_COLORS[item.classification];
            const borderCol = classColor;
            el.style.borderLeftColor = borderCol;

            let diffText = "";
            if (item.centipawn_loss) {
                diffText = `<span class="badge bg-danger-subtle text-danger ms-2">-${item.centipawn_loss} cp loss</span>`;
            }

            let alternativeText = "";
            if (item.best_move_san && item.best_move_san !== item.move_san) {
                alternativeText = `<span class="ms-3 text-muted small">Best was <strong class="text-success">${escapeHtml(item.best_move_san)}</strong></span>`;
            }

            const meta = window.getClassificationMeta ? window.getClassificationMeta(item.classification) : null;
            const iconHtml = window.renderClassificationCircleHtml
                ? window.renderClassificationCircleHtml(item.classification, "classification-circle-sm me-1")
                : "";
            const labelText = meta ? meta.label : item.classification;

            el.innerHTML = `
                <div class="d-flex justify-content-between align-items-center flex-wrap gap-2">
                    <div class="d-flex align-items-center flex-wrap gap-1">
                        <span class="badge bg-secondary me-1">Move ${item.move_number}</span>
                        <strong class="text-body">${item.player}:</strong>
                        <span class="fw-bold ms-1" style="font-size: 1.05rem;">${escapeHtml(item.move_san)}</span>
                        <span class="ms-2 d-inline-flex align-items-center fw-semibold small" style="color: ${classColor};">${iconHtml}${escapeHtml(labelText)}</span>
                        ${diffText}
                        ${alternativeText}
                    </div>
                    <a href="/analysis/${gameId}?ply=${item.ply_number}" class="btn btn-sm btn-outline-primary no-print d-inline-flex align-items-center">
                        <i data-lucide="external-link" class="me-1"></i>Analyze Move
                    </a>
                </div>
            `;
            container.appendChild(el);
        });
    }

    function renderEvalChart() {
        const canvas = document.getElementById("evalReportChart");
        if (!canvas || typeof Chart === "undefined") return;

        const moves = (fullGameData && fullGameData.moves) || [];
        const labels = [0];
        const data = [0];
        const pointColors = ["#7c5cff"];
        const pointRadii = [2];

        moves.forEach((m) => {
            labels.push(m.ply_number);
            let val = 0;
            if (m.eval_mate !== null && m.eval_mate !== undefined) {
                if (m.eval_mate === 0) {
                    const winner = checkmateWinnerFromFen(m.fen_after);
                    if (winner === "white") {
                        val = 8;
                    } else if (winner === "black") {
                        val = -8;
                    } else {
                        val = isWhiteMoveFromRecord(m) ? 8 : -8;
                    }
                } else {
                    val = m.eval_mate > 0 ? 8 : -8;
                }
            } else if (m.eval_cp !== null && m.eval_cp !== undefined) {
                val = m.eval_cp / 100.0;
            }

            // Invert for Black POV
            if (evalPov === "black") {
                val = -val;
            }
            data.push(val);

            const col = CLASSIFICATION_COLORS[m.classification] || "#7c5cff";
            pointColors.push(col);
            if (["Blunder", "Mistake", "Miss"].includes(m.classification)) {
                pointRadii.push(6);
            } else {
                pointRadii.push(2.5);
            }
        });

        const ct = window.getChessLabChartTheme ? window.getChessLabChartTheme() : {
            grid: "rgba(255, 255, 255, 0.06)", tick: "#94a3b8",
        };
        if (evalChart) {
            evalChart.data.labels = labels;
            evalChart.data.datasets[0].data = data;
            evalChart.data.datasets[0].pointBackgroundColor = pointColors;
            evalChart.data.datasets[0].pointRadius = pointRadii;
            evalChart.options.scales.y.title.text = evalPov === "white" ? "Evaluation (White +)" : "Evaluation (Black +)";
            evalChart.options.scales.y.title.color = ct.tick;
            evalChart.options.scales.y.ticks.color = ct.tick;
            evalChart.options.scales.y.grid.color = ct.grid;
            evalChart.options.scales.x.title.color = ct.tick;
            evalChart.options.scales.x.ticks.color = ct.tick;
            evalChart.options.scales.x.grid.color = ct.grid;
            evalChart.update();
        } else {
            evalChart = new Chart(canvas, {
                type: "line",
                data: {
                    labels: labels,
                    datasets: [{
                        label: "Evaluation (Pawns)",
                        data: data,
                        borderColor: "#22c55e",
                        backgroundColor: "rgba(34, 197, 94, 0.12)",
                        fill: true,
                        tension: 0.2,
                        pointBackgroundColor: pointColors,
                        pointRadius: pointRadii,
                    }],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    onClick: (e, elements) => {
                        if (elements && elements.length > 0) {
                            const idx = elements[0].index;
                            const ply = labels[idx];
                            if (ply > 0) {
                                window.location.href = `/analysis/${gameId}?ply=${ply}`;
                            }
                        }
                    },
                    scales: {
                        y: {
                            suggestedMin: -5,
                            suggestedMax: 5,
                            grid: { color: ct.grid },
                            ticks: { color: ct.tick },
                            title: { display: true, text: evalPov === "white" ? "Evaluation (White +)" : "Evaluation (Black +)", color: ct.tick },
                        },
                        x: {
                            grid: { color: ct.grid },
                            ticks: { color: ct.tick },
                            title: { display: true, text: "Ply Number", color: ct.tick },
                        },
                    },
                    plugins: {
                        legend: { display: false },
                        tooltip: {
                            callbacks: {
                                afterLabel: (context) => {
                                    const ply = labels[context.dataIndex];
                                    const move = moves.find(m => m.ply_number === ply);
                                    if (move && move.classification) {
                                        return `${move.move_san} (${move.classification})`;
                                    }
                                    return "";
                                }
                            }
                        }
                    }
                }
            });
        }
    }

    function renderMoveReviewTable() {
        const tbody = document.getElementById("moveReviewTableBody");
        if (!tbody) return;

        const moves = (fullGameData && fullGameData.moves) || [];
        tbody.innerHTML = "";

        if (!moves.length) {
            tbody.innerHTML = '<tr><td colspan="7" class="text-center text-muted py-3">No moves recorded for this game.</td></tr>';
            return;
        }

        let filteredMoves = moves;
        if (activeClassificationFilter) {
            filteredMoves = moves.filter((m) => {
                const normM = (m.classification || "").toLowerCase();
                const normF = activeClassificationFilter.toLowerCase();
                if (normF === "great") return normM === "great move" || normM === "great";
                if (normF === "book") return normM === "book move" || normM === "book";
                return normM === normF;
            });
        }

        if (!filteredMoves.length) {
            tbody.innerHTML = `<tr><td colspan="7" class="text-center text-muted py-3">No moves classified as "${escapeHtml(activeClassificationFilter)}".</td></tr>`;
            return;
        }

        filteredMoves.forEach((m) => {
            const isWhite = isWhiteMoveFromRecord(m);
            const moveNum = Math.ceil(m.ply_number / 2);
            const playerLabel = isWhite ? "White" : "Black";
            const classColor = CLASSIFICATION_COLORS[m.classification] || "#9e9e9e";
            const abbrev = CLASSIFICATION_ABBREV[m.classification] || "";

            let evalText = "—";
            if (m.eval_mate !== null && m.eval_mate !== undefined) {
                if (m.eval_mate === 0) {
                    const winner = checkmateWinnerFromFen(m.fen_after);
                    evalText = winner === "white" ? "1-0" : (winner === "black" ? "0-1" : "Checkmate");
                } else if (m.eval_mate > 0) {
                    evalText = `M${m.eval_mate}`;
                } else {
                    evalText = `-M${Math.abs(m.eval_mate)}`;
                }
            } else if (m.eval_cp !== null && m.eval_cp !== undefined) {
                const val = (m.eval_cp / 100.0).toFixed(2);
                evalText = m.eval_cp > 0 ? `+${val}` : val;
            }

            const meta = window.getClassificationMeta ? window.getClassificationMeta(m.classification) : null;
            const classCircle = m.classification && window.renderClassificationCircleHtml
                ? window.renderClassificationCircleHtml(m.classification, "classification-circle-sm me-2")
                : "";
            const classLabel = meta ? meta.label : (m.classification || "Unclassified");

            const tr = document.createElement("tr");
            tr.innerHTML = `
                <td><span class="badge bg-secondary-subtle text-body">${m.ply_number}</span></td>
                <td><small class="text-muted">${playerLabel}</small></td>
                <td><strong>${moveNum}.${isWhite ? '' : '..'} ${escapeHtml(m.move_san || m.move_uci)}</strong></td>
                <td>
                    <span class="d-inline-flex align-items-center fw-semibold small" style="color: ${m.classification ? classColor : 'inherit'};">
                        ${classCircle}${escapeHtml(classLabel)}
                    </span>
                </td>
                <td class="font-monospace small">${evalText}</td>
                <td class="small text-success">${escapeHtml(m.best_move_san || m.best_move_uci || "—")}</td>
                <td class="text-end">
                    <a href="/analysis/${gameId}?ply=${m.ply_number}" class="btn btn-sm btn-outline-primary py-0 px-2 d-inline-flex align-items-center" style="font-size: 0.78rem;">
                        <i data-lucide="layout-grid" class="me-1"></i>Board
                    </a>
                </td>
            `;
            tbody.appendChild(tr);
        });
        if (window.refreshLucideIcons) window.refreshLucideIcons();
    }

    function setupAiSummary() {
        const btnRefresh = document.getElementById("btnRefreshAiSummary");
        const statusEl = document.getElementById("reportAiStatus");
        const textEl = document.getElementById("reportAiSummaryText");

        async function fetchSummary() {
            if (!btnRefresh || !statusEl || !textEl) return;
            btnRefresh.disabled = true;
            statusEl.innerHTML = '<i data-lucide="loader-2" class="lucide-spin me-1"></i>Generating AI coaching summary from verified game metrics...';
            if (window.refreshLucideIcons) window.refreshLucideIcons();

            try {
                const game = fullGameData || await ChessAPI.getGame(gameId);
                const result = await ChessAPI.aiSummarizeGame({
                    moves: (game.moves || []).map(m => ({
                        ply_number: m.ply_number,
                        move_san: m.move_san,
                        classification: m.classification,
                        eval_cp: m.eval_cp,
                        eval_mate: m.eval_mate,
                        best_move_san: m.best_move_san,
                    })),
                    player_side: currentSide,
                    opening: game.opening,
                    headers: game.headers,
                });

                statusEl.innerHTML = "";
                const paragraphs = result.summary.split(/\n{2,}/)
                    .map(p => `<p class="mb-2">${escapeHtml(p.trim())}</p>`)
                    .join("");
                textEl.innerHTML = paragraphs;
            } catch (err) {
                statusEl.innerHTML = `<span class="text-muted d-inline-flex align-items-center"><i data-lucide="info" class="me-1"></i>AI summary unavailable (${escapeHtml(err.message)}). Deterministic metrics are shown above.</span>`;
                if (window.refreshLucideIcons) window.refreshLucideIcons();
            } finally {
                btnRefresh.disabled = false;
            }
        }

        if (btnRefresh) {
            btnRefresh.addEventListener("click", fetchSummary);
            fetchSummary();
        }
    }

    function capitalize(str) {
        if (!str) return "";
        return str.charAt(0).toUpperCase() + str.slice(1);
    }

    function escapeHtml(str) {
        if (str === null || str === undefined) return "";
        const div = document.createElement("div");
        div.textContent = String(str);
        return div.innerHTML;
    }

    window.addEventListener("chesslab:themechange", () => {
        const ct = window.getChessLabChartTheme ? window.getChessLabChartTheme() : {
            grid: "rgba(255, 255, 255, 0.06)", tick: "#94a3b8",
        };
        [phaseChart, evalChart].forEach((ch) => {
            if (!ch || !ch.options.scales) return;
            ["x", "y"].forEach((axis) => {
                const s = ch.options.scales[axis];
                if (!s) return;
                if (s.title) s.title.color = ct.tick;
                if (s.ticks) s.ticks.color = ct.tick;
                if (s.grid && s.grid.display !== false) s.grid.color = ct.grid;
            });
            ch.update("none");
        });
    });

    document.addEventListener("DOMContentLoaded", init);
})();
