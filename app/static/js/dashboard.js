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

    const CLASSIFICATION_COLORS = new Proxy({}, {
        get(_t, prop) {
            return window.classificationColor ? window.classificationColor(String(prop)) : "#94a3b8";
        },
    });

    async function init() {
        bindFilterEvents();
        bindThemeUpdates();
        await refreshDashboard();
    }

    function chartTheme() {
        return window.getChessLabChartTheme ? window.getChessLabChartTheme() : {
            grid: "rgba(255, 255, 255, 0.06)",
            tick: "#94a3b8",
            tooltipBg: "#161c24",
            tooltipText: "#f1f5f9",
            tooltipBorder: "rgba(255, 255, 255, 0.12)",
            accent: "#22c55e",
        };
    }

    function applyThemeToChart(chart, options = {}) {
        if (!chart) return;
        const ct = chartTheme();
        if (chart.options.scales) {
            ["x", "y"].forEach((axis) => {
                const s = chart.options.scales[axis];
                if (!s) return;
                if (s.title) s.title.color = ct.tick;
                if (s.ticks) s.ticks.color = ct.tick;
                if (s.grid && s.grid.display !== false) s.grid.color = ct.grid;
            });
        }
        if (chart.options.plugins && chart.options.plugins.tooltip) {
            const tt = chart.options.plugins.tooltip;
            tt.backgroundColor = ct.tooltipBg;
            tt.titleColor = ct.tooltipText;
            tt.bodyColor = ct.tooltipText;
            tt.borderColor = ct.tooltipBorder;
        }
        if (options.updateAccent && chart.data && chart.data.datasets && chart.data.datasets[0]) {
            chart.data.datasets[0].borderColor = ct.accent;
            chart.data.datasets[0].pointBackgroundColor = ct.accent;
        }
        chart.update("none");
    }

    function bindThemeUpdates() {
        window.addEventListener("chesslab:themechange", () => {
            applyThemeToChart(trendChart, { updateAccent: true });
            applyThemeToChart(phaseChart);
            applyThemeToChart(classChart);
        });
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
            applyThemeToChart(trendChart, { updateAccent: true });
            trendChart.update();
        } else {
            const ct = chartTheme();
            trendChart = new Chart(canvas, {
                type: "line",
                data: {
                    labels: labels,
                    datasets: [{
                        label: "Estimated Accuracy (%)",
                        data: accuracies,
                        borderColor: ct.accent,
                        backgroundColor: "rgba(34, 197, 94, 0.12)",
                        fill: true,
                        tension: 0.25,
                        pointRadius: 4,
                        pointHoverRadius: 6,
                        pointBackgroundColor: ct.accent,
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
                            title: { display: true, text: "Accuracy %", color: ct.tick },
                            grid: { color: ct.grid },
                            ticks: { color: ct.tick },
                        },
                        x: {
                            title: { display: true, text: "Game Date", color: ct.tick },
                            grid: { color: ct.grid },
                            ticks: { color: ct.tick },
                        },
                    },
                    plugins: {
                        legend: { display: false },
                        tooltip: {
                            backgroundColor: ct.tooltipBg,
                            borderColor: ct.tooltipBorder,
                            borderWidth: 1,
                            titleColor: ct.tooltipText,
                            bodyColor: ct.tooltipText,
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
            applyThemeToChart(phaseChart);
            phaseChart.update();
        } else {
            const ct = chartTheme();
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
                            title: { display: true, text: "Accuracy %", color: ct.tick },
                            grid: { color: ct.grid },
                            ticks: { color: ct.tick },
                        },
                        x: {
                            grid: { display: false },
                            ticks: { color: ct.tick },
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

        const keys = window.CLASSIFICATION_ORDER || [
            "Brilliant", "Great Move", "Book Move", "Best", "Excellent",
            "Good", "Inaccuracy", "Mistake", "Miss", "Blunder", "Forced Move"
        ];
        const labels = keys.map((k) => (window.getClassificationMeta ? window.getClassificationMeta(k).label : k));
        const vals = keys.map((k) => counts[k] || 0);
        const bgColors = keys.map((k) => CLASSIFICATION_COLORS[k] || "#9e9e9e");

        const existingChart = Chart.getChart(canvas);
        if (existingChart && existingChart !== classChart) {
            existingChart.destroy();
        }

        if (classChart) {
            classChart.data.labels = labels;
            classChart.data.datasets[0].data = vals;
            applyThemeToChart(classChart);
            classChart.update();
        } else {
            const ct = chartTheme();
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
                            title: { display: true, text: "Count", color: ct.tick },
                            grid: { color: ct.grid },
                            ticks: { color: ct.tick },
                        },
                        x: {
                            grid: { display: false },
                            ticks: { color: ct.tick, font: { size: 11 } },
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
            container.innerHTML = '<div class="col-12"><p class="text-muted small mb-0">More analyzed games needed to identify empirical patterns.</p></div>';
            return;
        }

        insights.forEach((ins) => {
            const col = document.createElement("div");
            col.className = "col-md-6";
            const card = document.createElement("div");
            card.className = `insight-card h-100 mb-0 ${ins.type === "warning" ? "warning" : (ins.type === "strength" || ins.type === "trend_positive" ? "strength" : "")}`;
            card.innerHTML = `
                <div class="fw-bold small mb-1 text-body">${escapeHtml(ins.title)}</div>
                <div class="small text-body-secondary">${escapeHtml(ins.description)}</div>
            `;
            col.appendChild(card);
            container.appendChild(col);
        });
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
