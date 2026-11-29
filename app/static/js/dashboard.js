/**
 * Player Accuracy Dashboard Controller (dashboard.js)
 * ===================================================
 * Coordinates dynamic filters, Chart.js trend & phase charts,
 * move classification distribution, and empirical insights.
 */

(function () {
    const root = document.getElementById("dashboardRoot");
    if (!root) return;

    let trendChart = null;
    let phaseChart = null;
    let classChart = null;
    let debounceTimer = null;

    const state = {
        range: "all",
        color: "all",
        result: "all",
        opening: "",
    };

    const CLASSIFICATION_COLORS = {
        "Brilliant": "#1ba6a6",
        "Great Move": "#3b82f6",
        "Best": "#22c55e",
        "Excellent": "#84cc16",
        "Good": "#a3e635",
        "Book Move": "#d5a450",
        "Inaccuracy": "#eab308",
        "Mistake": "#f97316",
        "Missed win": "#ef4444",
        "Blunder": "#dc2626",
        "Forced Move": "#94a3b8",
    };

    async function init() {
        bindFilterEvents();
        bindAiPatternButton();
        bindTableDelegation();
        bindChesscomSync();
        await refreshDashboard();
        await refreshChesscomStats();
    }

    function bindFilterEvents() {
        // Range buttons
        const rangeGroup = document.getElementById("filterRangeGroup");
        if (rangeGroup) {
            rangeGroup.querySelectorAll("button").forEach((btn) => {
                btn.addEventListener("click", () => {
                    rangeGroup.querySelectorAll("button").forEach((b) => {
                        b.className = "btn btn-outline-secondary";
                    });
                    btn.className = "btn btn-primary active";
                    state.range = btn.dataset.range || "all";
                    refreshDashboard();
                });
            });
        }

        // Color select
        const colorSelect = document.getElementById("filterColorSelect");
        if (colorSelect) {
            colorSelect.addEventListener("change", (e) => {
                state.color = e.target.value;
                refreshDashboard();
            });
        }

        // Result select
        const resultSelect = document.getElementById("filterResultSelect");
        if (resultSelect) {
            resultSelect.addEventListener("change", (e) => {
                state.result = e.target.value;
                refreshDashboard();
            });
        }

        // Opening input with debounce
        const openingInput = document.getElementById("filterOpeningInput");
        if (openingInput) {
            openingInput.addEventListener("input", (e) => {
                if (debounceTimer) clearTimeout(debounceTimer);
                debounceTimer = setTimeout(() => {
                    state.opening = e.target.value.trim();
                    refreshDashboard();
                }, 300);
            });
        }

        // Reset button
        const resetBtn = document.getElementById("btnResetFilters");
        if (resetBtn) {
            resetBtn.addEventListener("click", () => {
                state.range = "all";
                state.color = "all";
                state.result = "all";
                state.opening = "";

                if (colorSelect) colorSelect.value = "all";
                if (resultSelect) resultSelect.value = "all";
                if (openingInput) openingInput.value = "";
                if (rangeGroup) {
                    rangeGroup.querySelectorAll("button").forEach((b) => {
                        b.className = b.dataset.range === "all" ? "btn btn-primary active" : "btn btn-outline-secondary";
                    });
                }
                refreshDashboard();
            });
        }
    }

    async function refreshDashboard() {
        try {
            const data = await ChessAPI.getDashboardStats(state);
            try { renderMetricCards(data.summary || {}); } catch (e) { console.error("Error rendering metric cards:", e); }
            try { renderTrendChart(data.trends || [], data.summary || {}); } catch (e) { console.error("Error rendering trend chart:", e); }
            try { renderPhaseChart(data.phase_breakdown || {}); } catch (e) { console.error("Error rendering phase chart:", e); }
            try { renderClassificationsChart(data.classifications || {}); } catch (e) { console.error("Error rendering classifications chart:", e); }
            try { renderColorComparison(data.color_comparison || {}); } catch (e) { console.error("Error rendering color comparison:", e); }
            try { renderInsights(data.insights || []); } catch (e) { console.error("Error rendering insights:", e); }
            try { renderGamesTable(data.recent_games || []); } catch (e) { console.error("Error rendering games table:", e); }
        } catch (err) {
            console.error("Failed to load dashboard data:", err);
        }
    }

    function renderMetricCards(summary) {
        const totalSaved = summary.total_saved_games !== undefined ? summary.total_saved_games : (summary.total_analyzed_games || 0);
        const totalAnalyzed = summary.total_analyzed_games || 0;

        document.getElementById("cardTotalGames").textContent = totalAnalyzed > 0
            ? `${totalAnalyzed} / ${totalSaved}`
            : (totalSaved > 0 ? `${totalSaved} saved` : "0");

        document.getElementById("cardAvgAccuracy").textContent =
            summary.average_accuracy !== null && summary.average_accuracy !== undefined
                ? `${summary.average_accuracy}%`
                : "—%";

        document.getElementById("cardBestAccuracy").textContent =
            summary.best_accuracy !== null && summary.best_accuracy !== undefined
                ? `${summary.best_accuracy}%`
                : "—%";

        document.getElementById("cardTotalBlunders").textContent = summary.total_blunders || 0;
        document.getElementById("cardTotalMistakes").textContent = summary.total_mistakes || 0;
        document.getElementById("cardTotalInaccuracies").textContent = summary.total_inaccuracies || 0;

        // Unanalyzed games banner
        const banner = document.getElementById("noAnalysisBanner");
        if (banner) {
            if (totalSaved > 0 && totalAnalyzed === 0) {
                banner.classList.remove("d-none");
            } else {
                banner.classList.add("d-none");
            }
        }
    }

    function renderTrendChart(trends, summary) {
        const canvas = document.getElementById("trendChart");
        const emptyState = document.getElementById("trendChartEmptyState");
        const emptyText = document.getElementById("trendEmptyText");
        if (!canvas) return;

        if (typeof Chart === "undefined") {
            console.warn("Chart.js is not loaded for trend chart.");
            return;
        }

        if (!trends.length) {
            canvas.classList.add("d-none");
            if (emptyState) emptyState.classList.remove("d-none");
            if (emptyText) {
                if (summary && summary.total_saved_games > 0) {
                    emptyText.textContent = "Saved games require Stockfish Game Review before accuracy trends appear.";
                } else {
                    emptyText.textContent = "No analyzed games match the current filters.";
                }
            }
            if (trendChart) {
                trendChart.destroy();
                trendChart = null;
            }
            return;
        }

        canvas.classList.remove("d-none");
        if (emptyState) emptyState.classList.add("d-none");

        const labels = trends.map((t, idx) => t.date || `#${idx + 1}`);
        const accuracies = trends.map((t) => (t.accuracy !== null ? t.accuracy : 50));

        // Destroy any existing chart on this canvas to avoid Chart.js conflicts
        const existingChart = Chart.getChart(canvas);
        if (existingChart && existingChart !== trendChart) {
            existingChart.destroy();
        }

        if (trendChart) {
            trendChart.data.labels = labels;
            trendChart.data.datasets[0].data = accuracies;
            trendChart.update();
        } else {
            trendChart = new Chart(canvas, {
                type: "line",
                data: {
                    labels: labels,
                    datasets: [{
                        label: "Estimated Accuracy (%)",
                        data: accuracies,
                        borderColor: "#22c55e",
                        backgroundColor: "rgba(34, 197, 94, 0.12)",
                        fill: true,
                        tension: 0.25,
                        pointRadius: 4,
                        pointHoverRadius: 6,
                        pointBackgroundColor: "#22c55e",
                        pointBorderColor: "#ffffff",
                    }],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    onClick: (e, elements) => {
                        if (elements && elements.length > 0) {
                            const index = elements[0].index;
                            const game = trends[index];
                            if (game && game.game_id) {
                                window.location.href = `/report/${game.game_id}`;
                            }
                        }
                    },
                    scales: {
                        y: {
                            min: 0,
                            max: 100,
                            title: { display: true, text: "Accuracy %", color: "#94a3b8" },
                            grid: { color: "rgba(255, 255, 255, 0.05)" },
                            ticks: { color: "#94a3b8" },
                        },
                        x: {
                            title: { display: true, text: "Game Date", color: "#94a3b8" },
                            grid: { color: "rgba(255, 255, 255, 0.05)" },
                            ticks: { color: "#94a3b8" },
                        },
                    },
                    plugins: {
                        legend: { display: false },
                        tooltip: {
                            backgroundColor: "#161b22",
                            borderColor: "rgba(255, 255, 255, 0.12)",
                            borderWidth: 1,
                            titleColor: "#f1f5f9",
                            bodyColor: "#cbd5e1",
                            callbacks: {
                                title: (ctx) => {
                                    const g = trends[ctx[0].dataIndex];
                                    return g ? `${g.date} vs ${g.opponent}` : "";
                                },
                                afterBody: (ctx) => {
                                    const g = trends[ctx[0].dataIndex];
                                    if (!g) return [];
                                    return [
                                        `Result: ${g.result || "*"}`,
                                        `Opening: ${g.opening}`,
                                        `Blunders: ${g.blunders}`,
                                        "Click point to view Performance Report",
                                    ];
                                },
                            },
                        },
                    },
                },
            });
        }
    }

    function renderPhaseChart(phases) {
        const canvas = document.getElementById("dashboardPhaseChart");
        if (!canvas) return;

        const op = phases.opening || { accuracy: 0, moves_analyzed: 0 };
        const mid = phases.middlegame || { accuracy: 0, moves_analyzed: 0 };
        const end = phases.endgame || { accuracy: 0, moves_analyzed: 0 };

        const elOp = document.getElementById("sampleOpeningMoves");
        const elMid = document.getElementById("sampleMiddlegameMoves");
        const elEnd = document.getElementById("sampleEndgameMoves");
        if (elOp) elOp.textContent = `${op.moves_analyzed} plies`;
        if (elMid) elMid.textContent = `${mid.moves_analyzed} plies`;
        if (elEnd) elEnd.textContent = `${end.moves_analyzed} plies`;

        if (typeof Chart === "undefined") {
            console.warn("Chart.js is not loaded for phase chart.");
            return;
        }

        const dataVals = [op.accuracy || 0, mid.accuracy || 0, end.accuracy || 0];

        const existingChart = Chart.getChart(canvas);
        if (existingChart && existingChart !== phaseChart) {
            existingChart.destroy();
        }

        if (phaseChart) {
            phaseChart.data.datasets[0].data = dataVals;
            phaseChart.update();
        } else {
            phaseChart = new Chart(canvas, {
                type: "bar",
                data: {
                    labels: ["Opening", "Middlegame", "Endgame"],
                    datasets: [{
                        data: dataVals,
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
                            title: { display: true, text: "Accuracy %", color: "#94a3b8" },
                            grid: { color: "rgba(255, 255, 255, 0.05)" },
                            ticks: { color: "#94a3b8" },
                        },
                        x: {
                            grid: { display: false },
                            ticks: { color: "#94a3b8" },
                        },
                    },
                    plugins: { legend: { display: false } },
                },
            });
        }
    }

    function renderClassificationsChart(counts) {
        const canvas = document.getElementById("classificationsChart");
        if (!canvas) return;

        if (typeof Chart === "undefined") {
            console.warn("Chart.js is not loaded for classifications chart.");
            return;
        }

        const keys = [
            "Brilliant", "Great Move", "Best", "Excellent", "Good",
            "Book Move", "Inaccuracy", "Mistake", "Missed win", "Blunder"
        ];
        const labels = keys;
        const vals = keys.map((k) => counts[k] || 0);
        const bgColors = keys.map((k) => CLASSIFICATION_COLORS[k] || "#9e9e9e");

        const existingChart = Chart.getChart(canvas);
        if (existingChart && existingChart !== classChart) {
            existingChart.destroy();
        }

        if (classChart) {
            classChart.data.labels = labels;
            classChart.data.datasets[0].data = vals;
            classChart.update();
        } else {
            classChart = new Chart(canvas, {
                type: "bar",
                data: {
                    labels: labels,
                    datasets: [{
                        data: vals,
                        backgroundColor: bgColors,
                        borderRadius: 6,
                    }],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        y: {
                            beginAtZero: true,
                            title: { display: true, text: "Count", color: "#94a3b8" },
                            grid: { color: "rgba(255, 255, 255, 0.05)" },
                            ticks: { color: "#94a3b8" },
                        },
                        x: {
                            grid: { display: false },
                            ticks: { color: "#94a3b8", font: { size: 11 } },
                        },
                    },
                    plugins: { legend: { display: false } },
                },
            });
        }
    }

    function renderColorComparison(colorComp) {
        const wAcc = colorComp.white && colorComp.white.accuracy !== null ? `${colorComp.white.accuracy}%` : "—%";
        const bAcc = colorComp.black && colorComp.black.accuracy !== null ? `${colorComp.black.accuracy}%` : "—%";

        const elW = document.getElementById("whiteAccuracyVal");
        const elB = document.getElementById("blackAccuracyVal");
        if (elW) elW.textContent = wAcc;
        if (elB) elB.textContent = bAcc;

        const elWGames = document.getElementById("whiteGamesCount");
        const elBGames = document.getElementById("blackGamesCount");
        if (elWGames) elWGames.textContent = `${(colorComp.white && colorComp.white.games) || 0} games recorded`;
        if (elBGames) elBGames.textContent = `${(colorComp.black && colorComp.black.games) || 0} games recorded`;
    }

    function renderInsights(insights) {
        const container = document.getElementById("insightsContainer");
        if (!container) return;
        container.innerHTML = "";

        if (!insights.length) {
            container.innerHTML = '<p class="text-muted small mb-0">More analyzed games needed to identify empirical patterns.</p>';
            return;
        }

        insights.forEach((ins) => {
            const card = document.createElement("div");
            card.className = `insight-card ${ins.type === "warning" ? "warning" : (ins.type === "strength" || ins.type === "trend_positive" ? "strength" : "")}`;
            card.innerHTML = `
                <div class="fw-bold small mb-1 text-light">${escapeHtml(ins.title)}</div>
                <div class="small text-body-secondary">${escapeHtml(ins.description)}</div>
            `;
            container.appendChild(card);
        });
    }

    function renderGamesTable(games) {
        const tbody = document.getElementById("analyzedGamesTableBody");
        const emptyState = document.getElementById("gamesTableEmptyState");
        const countBadge = document.getElementById("tableGamesCountBadge");
        if (!tbody) return;

        tbody.innerHTML = "";
        if (countBadge) countBadge.textContent = `${games.length} Game${games.length === 1 ? "" : "s"}`;

        if (!games.length) {
            if (emptyState) emptyState.classList.remove("d-none");
            return;
        }

        if (emptyState) emptyState.classList.add("d-none");

        games.forEach((g) => {
            const tr = document.createElement("tr");
            tr.className = "game-row";
            tr.dataset.gameId = g.game_id;

            let accBadge = '<span class="text-muted">—</span>';
            if (g.accuracy !== null && g.accuracy !== undefined) {
                const badgeColor = g.accuracy >= 80 ? "bg-success" : (g.accuracy >= 65 ? "bg-warning text-dark" : "bg-danger");
                accBadge = `<span class="badge ${badgeColor}">${g.accuracy}%</span>`;
            }

            const blundersBadge = g.blunders > 0
                ? `<span class="badge bg-danger-subtle text-danger fw-bold">${g.blunders}</span>`
                : '<span class="text-muted">0</span>';

            const statusBadge = `<span class="badge ${g.status_badge || 'bg-secondary'}">${escapeHtml(g.status || 'Saved')}</span>`;

            const matchupText = `${escapeHtml(g.white || 'White')} vs ${escapeHtml(g.black || 'Black')}`;
            const chesscomLink = g.game_url
                ? `<a href="${escapeHtml(g.game_url)}" target="_blank" rel="noopener noreferrer" class="text-success ms-1 small" title="View on Chess.com"><i data-lucide="external-link"></i></a>`
                : "";
            const timeControlBadge = g.time_control
                ? `<span class="badge bg-dark border text-muted small ms-1" style="font-size:0.68rem;">${escapeHtml(g.time_control)}</span>`
                : "";

            let reportBtn = "";
            if (g.can_view_report) {
                reportBtn = `
                    <a href="/report/${g.game_id}" class="btn btn-sm btn-outline-primary px-3.5 py-1.5 me-1.5 fw-semibold d-inline-flex align-items-center gap-1.5 text-nowrap" style="min-height: 36px; font-size: 0.84rem;" title="View Game Performance Report">
                        <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="lucide lucide-pie-chart"><path d="M21.21 15.89A10 10 0 1 1 8 2.83"/><path d="M22 12A10 10 0 0 0 12 2v10z"/></svg><span>Report</span>
                    </a>
                `;
            } else {
                reportBtn = `
                    <a href="/report/${g.game_id}?auto_review=1" class="btn btn-sm btn-primary px-3.5 py-1.5 me-1.5 fw-semibold shadow-sm d-inline-flex align-items-center gap-1.5 text-nowrap" style="min-height: 36px; font-size: 0.84rem;" title="Run Game Review">
                        <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="lucide lucide-sparkles"><path d="m12 3-1.912 5.813a2 2 0 0 1-1.275 1.275L3 12l5.813 1.912a2 2 0 0 1 1.275 1.275L12 21l1.912-5.813a2 2 0 0 1 1.275-1.275L21 12l-5.813-1.912a2 2 0 0 1-1.275-1.275L12 3Z"/></svg><span>Analyze</span>
                    </a>
                `;
            }

            tr.innerHTML = `
                <td class="text-muted small">${escapeHtml(g.date)}</td>
                <td><strong class="text-light">${matchupText}</strong>${chesscomLink}${timeControlBadge}</td>
                <td>${escapeHtml(g.opponent)}</td>
                <td><span class="badge bg-dark border text-capitalize">${escapeHtml(g.player_side)}</span></td>
                <td class="small text-truncate" style="max-width: 160px;" title="${escapeHtml(g.opening)}">${escapeHtml(g.opening)}</td>
                <td><span class="badge bg-secondary-subtle text-body">${escapeHtml(g.result || "*")}</span></td>
                <td>${statusBadge}</td>
                <td>${accBadge}</td>
                <td>${blundersBadge}</td>
                <td class="text-end text-nowrap">
                    ${reportBtn}
                    <a href="/analysis/${g.game_id}" class="btn btn-sm btn-outline-secondary px-3.5 py-1.5 me-1.5 fw-semibold d-inline-flex align-items-center gap-1.5 text-nowrap" style="min-height: 36px; font-size: 0.84rem;" title="Open Analysis Board">
                        <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="lucide lucide-layout-grid"><rect width="7" height="7" x="3" y="3" rx="1"/><rect width="7" height="7" x="14" y="3" rx="1"/><rect width="7" height="7" x="14" y="14" rx="1"/><rect width="7" height="7" x="3" y="14" rx="1"/></svg><span>Board</span>
                    </a>
                    <button class="btn btn-sm btn-outline-danger px-3 py-1.5 btn-delete-dashboard-game d-inline-flex align-items-center gap-1.5 text-nowrap" style="min-height: 36px; font-size: 0.84rem;" data-game-id="${g.game_id}" title="Delete Saved Game">
                        <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="lucide lucide-trash-2"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/><line x1="10" x2="10" y1="11" y2="17"/><line x1="14" x2="14" y1="11" y2="17"/></svg>
                    </button>
                </td>
            `;
            tbody.appendChild(tr);
        });
        if (window.refreshLucideIcons) window.refreshLucideIcons();
    }

    function bindTableDelegation() {
        const tbody = document.getElementById("analyzedGamesTableBody");
        if (!tbody) return;

        tbody.addEventListener("click", async (e) => {
            const delBtn = e.target.closest(".btn-delete-dashboard-game");
            if (!delBtn) return;

            const gameId = delBtn.dataset.gameId;
            if (!gameId) return;

            if (!confirm("Are you sure you want to delete this saved game? This action cannot be undone.")) {
                return;
            }

            delBtn.disabled = true;
            try {
                await ChessAPI.deleteGame(gameId);
                const row = delBtn.closest("tr");
                if (row) row.remove();
                await refreshDashboard();
            } catch (err) {
                alert(`Could not delete game: ${err.message}`);
                delBtn.disabled = false;
            }
        });
    }

    function bindAiPatternButton() {
        const btn = document.getElementById("btnFetchAiPatterns");
        const status = document.getElementById("aiPatternStatus");
        const output = document.getElementById("aiPatternOutput");
        if (!btn || !output) return;

        btn.addEventListener("click", async () => {
            btn.disabled = true;
            status.innerHTML = '<i data-lucide="loader-2" class="lucide-spin me-1"></i>Analyzing cross-game patterns with AI...';
            if (window.refreshLucideIcons) window.refreshLucideIcons();

            try {
                const res = await ChessAPI.aiPatternSummary(20);
                status.innerHTML = "";
                const paragraphs = res.summary.split(/\n{2,}/)
                    .map((p) => `<p class="mb-2">${escapeHtml(p.trim())}</p>`)
                    .join("");
                output.innerHTML = paragraphs;
            } catch (err) {
                status.innerHTML = `<span class="text-muted small d-inline-flex align-items-center"><i data-lucide="info" class="me-1"></i>AI pattern summary unavailable (${escapeHtml(err.message)}). Empirical insights are listed on the left.</span>`;
                if (window.refreshLucideIcons) window.refreshLucideIcons();
            } finally {
                btn.disabled = false;
            }
        });
    }

    function bindChesscomSync() {
        const syncButtons = [
            document.getElementById("btnSyncChesscom"),
            document.getElementById("btnHeaderSync"),
        ].filter(Boolean);

        syncButtons.forEach((btn) => {
            btn.addEventListener("click", async () => {
                const originalHtml = btn.innerHTML;
                btn.disabled = true;
                btn.innerHTML = '<i data-lucide="loader-2" class="lucide-spin me-1"></i>Syncing...';
                if (window.refreshLucideIcons) window.refreshLucideIcons();
                try {
                    const res = await ChessAPI.syncChesscom();
                    const d = res.data || res;
                    const count = d.imported || 0;
                    const skipped = d.skipped || 0;
                    await refreshDashboard();
                    await refreshChesscomStats();
                    alert(`Synchronization complete! Imported ${count} new game${count === 1 ? '' : 's'} (${skipped} already imported).`);
                } catch (err) {
                    alert(`Chess.com sync failed: ${err.message}`);
                } finally {
                    btn.disabled = false;
                    btn.innerHTML = originalHtml;
                    if (window.refreshLucideIcons) window.refreshLucideIcons();
                }
            });
        });

        const btnBatchAnalyze = document.getElementById("btnBatchAnalyzeChesscom");
        if (btnBatchAnalyze) {
            btnBatchAnalyze.addEventListener("click", async () => {
                const orig = btnBatchAnalyze.innerHTML;
                btnBatchAnalyze.disabled = true;
                btnBatchAnalyze.innerHTML = '<i data-lucide="loader-2" class="lucide-spin me-1"></i>Analyzing Games...';
                if (window.refreshLucideIcons) window.refreshLucideIcons();
                try {
                    const res = await ChessAPI.analyzeRecentChesscom(5, 10);
                    const d = res.data || res;
                    await refreshDashboard();
                    await refreshChesscomStats();
                    alert(`Successfully analyzed ${d.analyzed_games || 0} games with Stockfish! Accuracy trends and performance charts are now updated.`);
                } catch (err) {
                    alert(`Batch analysis failed: ${err.message}`);
                } finally {
                    btnBatchAnalyze.disabled = false;
                    btnBatchAnalyze.innerHTML = orig;
                    if (window.refreshLucideIcons) window.refreshLucideIcons();
                }
            });
        }

        const btnSaveModal = document.getElementById("btnSaveAndSyncModal");
        const modalInput = document.getElementById("modalChesscomInput");
        const modalAlert = document.getElementById("modalStatusAlert");

        if (btnSaveModal && modalInput) {
            btnSaveModal.addEventListener("click", async () => {
                const username = modalInput.value.trim();
                if (!username) {
                    if (modalAlert) {
                        modalAlert.className = "alert alert-danger py-2 small mb-0";
                        modalAlert.textContent = "Please enter your Chess.com username.";
                        modalAlert.classList.remove("d-none");
                    }
                    return;
                }

                btnSaveModal.disabled = true;
                const origHtml = btnSaveModal.innerHTML;
                btnSaveModal.innerHTML = '<i data-lucide="loader-2" class="lucide-spin me-1"></i>Connecting...';
                if (window.refreshLucideIcons) window.refreshLucideIcons();

                if (modalAlert) {
                    modalAlert.className = "alert alert-info py-2 small mb-0";
                    modalAlert.textContent = "Fetching archives from Chess.com...";
                    modalAlert.classList.remove("d-none");
                }

                try {
                    const res = await ChessAPI.syncChesscom({ username });
                    const d = res.data || res;

                    if (modalAlert) {
                        modalAlert.className = "alert alert-success py-2 small mb-0";
                        modalAlert.textContent = `Success! Imported ${d.imported || 0} games from Chess.com.`;
                    }

                    setTimeout(() => {
                        const modalEl = document.getElementById("changeChesscomModal");
                        if (modalEl && window.bootstrap && window.bootstrap.Modal) {
                            const modalInstance = window.bootstrap.Modal.getInstance(modalEl);
                            if (modalInstance) modalInstance.hide();
                        }
                        window.location.reload();
                    }, 1200);

                } catch (err) {
                    if (modalAlert) {
                        modalAlert.className = "alert alert-danger py-2 small mb-0";
                        modalAlert.textContent = err.message || "Failed to synchronize Chess.com games.";
                        modalAlert.classList.remove("d-none");
                    }
                    btnSaveModal.disabled = false;
                    btnSaveModal.innerHTML = origHtml;
                }
            });
        }
    }

    async function refreshChesscomStats() {
        try {
            const res = await ChessAPI.getChesscomStats();
            const stats = res.data || res;
            if (!stats) return;

            const elTotal = document.getElementById("ccTotalImported");
            const elWB = document.getElementById("ccWhiteBlack");
            const elWins = document.getElementById("ccWins");
            const elLosses = document.getElementById("ccLosses");
            const elDraws = document.getElementById("ccDraws");
            const elRate = document.getElementById("ccWinRate");
            const elHandle = document.getElementById("chesscomUserHandle");
            const elLastSync = document.getElementById("chesscomLastSyncText");

            if (elTotal) elTotal.textContent = stats.total_imported || 0;
            if (elWB) elWB.textContent = `${stats.white_games || 0} / ${stats.black_games || 0}`;
            if (elWins) elWins.textContent = stats.wins || 0;
            if (elLosses) elLosses.textContent = stats.losses || 0;
            if (elDraws) elDraws.textContent = stats.draws || 0;
            if (elRate) elRate.textContent = `${stats.win_percentage || 0}%`;

            if (elHandle && stats.username) {
                elHandle.textContent = stats.username;
            }
            if (elLastSync && stats.last_synced_at) {
                try {
                    const dt = new Date(stats.last_synced_at);
                    elLastSync.textContent = "Last synced: " + dt.toLocaleString();
                } catch {
                    elLastSync.textContent = "Last synced: " + stats.last_synced_at;
                }
            }

            // Render Recent Chess.com Games with side Analyze button
            const recentContainer = document.getElementById("ccRecentGamesList");
            const placeholder = document.getElementById("ccNoGamesPlaceholder");
            const badge = document.getElementById("ccRecentGamesBadge");
            const recent = stats.recent_activity || [];

            if (badge) {
                badge.textContent = `${recent.length} game${recent.length === 1 ? '' : 's'}`;
            }

            if (!recent.length) {
                if (recentContainer) recentContainer.innerHTML = "";
                if (placeholder) placeholder.classList.remove("d-none");
            } else {
                if (placeholder) placeholder.classList.add("d-none");
                if (recentContainer) {
                    recentContainer.innerHTML = "";
                    recent.forEach((g) => {
                        const item = document.createElement("div");
                        item.className = "d-flex justify-content-between align-items-center p-2 rounded bg-body border border-secondary-subtle flex-wrap gap-2";

                        let outcomeBadge = '<span class="badge bg-secondary-subtle text-muted">Unknown</span>';
                        if (g.outcome === "Won") {
                            outcomeBadge = '<span class="badge bg-success-subtle text-success border border-success-subtle fw-bold d-inline-flex align-items-center"><i data-lucide="trophy" class="me-1"></i>Won</span>';
                        } else if (g.outcome === "Lost") {
                            outcomeBadge = '<span class="badge bg-danger-subtle text-danger border border-danger-subtle fw-bold d-inline-flex align-items-center"><i data-lucide="x" class="me-1"></i>Lost</span>';
                        } else if (g.outcome === "Drew") {
                            outcomeBadge = '<span class="badge bg-warning-subtle text-warning border border-warning-subtle fw-bold d-inline-flex align-items-center"><i data-lucide="scale" class="me-1"></i>Draw</span>';
                        }

                        const sideBadge = g.side === "white"
                            ? '<span class="badge bg-light text-dark border px-2 d-inline-flex align-items-center"><i data-lucide="circle" class="text-light me-1" style="width:0.6rem; height:0.6rem;"></i>White</span>'
                            : '<span class="badge bg-dark text-light border px-2 d-inline-flex align-items-center"><i data-lucide="circle-dot" class="text-secondary me-1" style="width:0.6rem; height:0.6rem;"></i>Black</span>';

                        const tcBadge = g.time_control
                            ? `<span class="badge bg-dark border text-muted small d-inline-flex align-items-center"><i data-lucide="clock" class="me-1 text-primary"></i>${escapeHtml(g.time_control)}</span>`
                            : "";

                        let analysisBadge = "";
                        let actionButtons = "";

                        const chesscomExtBtn = g.game_url
                            ? `<a href="${escapeHtml(g.game_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-outline-secondary px-3.5 py-1.5 fw-semibold d-inline-flex align-items-center gap-1.5 text-nowrap" style="min-height: 36px; font-size: 0.84rem;" title="Open match on Chess.com">
                                <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="lucide lucide-external-link"><path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/></svg>
                                <span>Chess.com</span>
                            </a>`
                            : "";

                        if (g.is_analyzed) {
                            const accStr = (g.accuracy !== null && g.accuracy !== undefined) ? `${g.accuracy}% Acc` : "Reviewed";
                            analysisBadge = `<span class="badge bg-success-subtle text-success border border-success-subtle fw-semibold d-inline-flex align-items-center"><i data-lucide="line-chart" class="me-1"></i>${accStr}</span>`;
                            actionButtons = `
                                <a href="/report/${g.game_id}" class="btn btn-sm btn-outline-primary px-3.5 py-1.5 fw-semibold d-inline-flex align-items-center gap-1.5 text-nowrap" style="min-height: 36px; font-size: 0.84rem;" title="View Game Performance Report">
                                    <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="lucide lucide-pie-chart"><path d="M21.21 15.89A10 10 0 1 1 8 2.83"/><path d="M22 12A10 10 0 0 0 12 2v10z"/></svg>
                                    <span>Report</span>
                                </a>
                                <a href="/analysis/${g.game_id}" class="btn btn-sm btn-outline-secondary px-3.5 py-1.5 fw-semibold d-inline-flex align-items-center gap-1.5 text-nowrap" style="min-height: 36px; font-size: 0.84rem;" title="Analyze on Board">
                                    <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="lucide lucide-layout-grid"><rect width="7" height="7" x="3" y="3" rx="1"/><rect width="7" height="7" x="14" y="3" rx="1"/><rect width="7" height="7" x="14" y="14" rx="1"/><rect width="7" height="7" x="3" y="14" rx="1"/></svg>
                                    <span>Board</span>
                                </a>
                            `;
                        } else {
                            analysisBadge = `<span class="badge bg-secondary-subtle text-muted">Unanalyzed</span>`;
                            actionButtons = `
                                <a href="/report/${g.game_id}?auto_review=1" class="btn btn-sm btn-primary px-3.5 py-1.5 fw-semibold shadow-sm d-inline-flex align-items-center gap-1.5 text-nowrap" style="min-height: 36px; font-size: 0.84rem;" title="Run Stockfish Game Review">
                                    <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="lucide lucide-sparkles"><path d="m12 3-1.912 5.813a2 2 0 0 1-1.275 1.275L3 12l5.813 1.912a2 2 0 0 1 1.275 1.275L12 21l1.912-5.813a2 2 0 0 1 1.275-1.275L21 12l-5.813-1.912a2 2 0 0 1-1.275-1.275L12 3Z"/></svg>
                                    <span>Analyze</span>
                                </a>
                                <a href="/analysis/${g.game_id}" class="btn btn-sm btn-outline-secondary px-3.5 py-1.5 fw-semibold d-inline-flex align-items-center gap-1.5 text-nowrap" style="min-height: 36px; font-size: 0.84rem;" title="Analyze on Board">
                                    <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="lucide lucide-layout-grid"><rect width="7" height="7" x="3" y="3" rx="1"/><rect width="7" height="7" x="14" y="3" rx="1"/><rect width="7" height="7" x="14" y="14" rx="1"/><rect width="7" height="7" x="3" y="14" rx="1"/></svg>
                                    <span>Board</span>
                                </a>
                            `;
                        }

                        item.innerHTML = `
                            <div class="d-flex align-items-center gap-2 flex-wrap">
                                ${outcomeBadge}
                                ${sideBadge}
                                ${analysisBadge}
                                <div class="ms-1">
                                    <div class="fw-semibold small text-light">
                                        ${escapeHtml(g.white)} <span class="text-muted fw-normal">vs</span> ${escapeHtml(g.black)}
                                    </div>
                                    <div class="text-muted" style="font-size: 0.75rem;">
                                        <span class="d-inline-flex align-items-center"><i data-lucide="calendar" class="me-1"></i>${escapeHtml(g.date)}</span>
                                        ${tcBadge ? `<span class="ms-2">${tcBadge}</span>` : ""}
                                    </div>
                                </div>
                            </div>
                            <div class="d-flex align-items-center gap-2 ms-auto flex-wrap">
                                ${chesscomExtBtn}
                                ${actionButtons}
                            </div>
                        `;
                        recentContainer.appendChild(item);
                    });
                    if (window.refreshLucideIcons) {
                        window.refreshLucideIcons();
                    }
                }
            }
        } catch {
            // Silently ignore if offline
        }
    }

    function escapeHtml(str) {
        if (!str) return "";
        const div = document.createElement("div");
        div.textContent = str;
        return div.innerHTML;
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();
