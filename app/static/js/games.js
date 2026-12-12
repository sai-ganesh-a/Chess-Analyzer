/**
 * Games Management Controller (games.js)
 * ======================================
 * Powers the dedicated Games page:
 * - Chess.com synchronization, stats, and account modal
 * - Tab 1: Chess.com Games (fetched/imported matches)
 * - Tab 2: Saved & Analyzed Games (all stored ChessLab games with search, filters, pagination, and actions)
 */

(function () {
    const root = document.getElementById("gamesRoot");
    if (!root) return;

    const PAGE_SIZE = 15;
    let allSavedGames = [];
    let filteredSavedGames = [];
    let currentPage = 1;

    const filterState = {
        search: "",
        color: "all",
        result: "all",
        status: "all",
    };

    async function init() {
        bindChesscomSync();
        bindSavedFilters();
        bindTableDelegation();
        await Promise.all([refreshChesscomStats(), refreshSavedGames()]);
    }

    function showFeedback(message, type = "info") {
        const alertEl = document.getElementById("syncFeedbackAlert");
        if (!alertEl) return;
        alertEl.className = `alert alert-${type} py-2 small mb-3`;
        alertEl.textContent = message;
        alertEl.classList.remove("d-none");
    }

    function bindChesscomSync() {
        const btnSync = document.getElementById("btnSyncChesscom");
        if (btnSync) {
            btnSync.addEventListener("click", async () => {
                const originalHtml = btnSync.innerHTML;
                btnSync.disabled = true;
                btnSync.innerHTML = '<i data-lucide="loader-2" class="lucide-spin me-1"></i>Syncing...';
                if (window.refreshLucideIcons) window.refreshLucideIcons();
                try {
                    const res = await ChessAPI.syncChesscom();
                    const d = res.data || res;
                    const count = d.imported || 0;
                    const skipped = d.skipped || 0;
                    await Promise.all([refreshChesscomStats(), refreshSavedGames()]);
                    showFeedback(
                        `Synchronization complete! Imported ${count} new game${count === 1 ? "" : "s"} (${skipped} already imported).`,
                        "success"
                    );
                } catch (err) {
                    showFeedback(`Chess.com sync failed: ${err.message}`, "danger");
                } finally {
                    btnSync.disabled = false;
                    btnSync.innerHTML = originalHtml;
                    if (window.refreshLucideIcons) window.refreshLucideIcons();
                }
            });
        }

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
                    await Promise.all([refreshChesscomStats(), refreshSavedGames()]);
                    showFeedback(
                        `Successfully analyzed ${d.analyzed_games || 0} game(s) with Stockfish!`,
                        "success"
                    );
                } catch (err) {
                    showFeedback(`Batch analysis failed: ${err.message}`, "danger");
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
                    }, 1000);
                } catch (err) {
                    if (modalAlert) {
                        modalAlert.className = "alert alert-danger py-2 small mb-0";
                        modalAlert.textContent = err.message || "Failed to synchronize Chess.com games.";
                        modalAlert.classList.remove("d-none");
                    }
                    btnSaveModal.disabled = false;
                    btnSaveModal.innerHTML = origHtml;
                    if (window.refreshLucideIcons) window.refreshLucideIcons();
                }
            });
        }
    }

    async function refreshChesscomStats() {
        const loadingEl = document.getElementById("ccGamesLoading");
        if (loadingEl) loadingEl.classList.remove("d-none");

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

            renderChesscomGames(stats.recent_activity || []);
        } catch (err) {
            console.error("Failed to load Chess.com stats:", err);
        } finally {
            if (loadingEl) loadingEl.classList.add("d-none");
        }
    }

    function renderChesscomGames(recent) {
        const recentContainer = document.getElementById("ccRecentGamesList");
        const placeholder = document.getElementById("ccNoGamesPlaceholder");
        const badge = document.getElementById("ccRecentGamesBadge");

        if (badge) {
            badge.textContent = String(recent.length);
        }

        if (!recentContainer) return;
        recentContainer.innerHTML = "";

        if (!recent.length) {
            if (placeholder) placeholder.classList.remove("d-none");
            return;
        }

        if (placeholder) placeholder.classList.add("d-none");

        recent.forEach((g) => {
            const item = document.createElement("div");
            item.className = "cc-game-item d-flex justify-content-between align-items-center flex-wrap gap-2";

            let outcomeBadge = '<span class="badge bg-secondary-subtle text-muted">Unknown</span>';
            if (g.outcome === "Won") {
                outcomeBadge = '<span class="badge bg-success-subtle text-success border border-success-subtle fw-semibold d-inline-flex align-items-center"><i data-lucide="trophy" class="me-1 lucide-sm"></i>Won</span>';
            } else if (g.outcome === "Lost") {
                outcomeBadge = '<span class="badge bg-danger-subtle text-danger border border-danger-subtle fw-semibold d-inline-flex align-items-center"><i data-lucide="x" class="me-1 lucide-sm"></i>Lost</span>';
            } else if (g.outcome === "Drew") {
                outcomeBadge = '<span class="badge bg-warning-subtle text-warning border border-warning-subtle fw-semibold d-inline-flex align-items-center"><i data-lucide="scale" class="me-1 lucide-sm"></i>Draw</span>';
            }

            const sideBadge = g.side === "white"
                ? '<span class="badge bg-light text-dark border px-2 d-inline-flex align-items-center">White</span>'
                : '<span class="badge bg-dark text-light border px-2 d-inline-flex align-items-center">Black</span>';

            const tcBadge = g.time_control
                ? `<span class="badge bg-secondary-subtle text-muted small d-inline-flex align-items-center"><i data-lucide="clock" class="me-1 text-info lucide-sm"></i>${escapeHtml(g.time_control)}</span>`
                : "";

            let analysisBadge = "";
            let actionButtons = "";

            const chesscomExtBtn = g.game_url
                ? `<a href="${escapeHtml(g.game_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-outline-secondary d-inline-flex align-items-center gap-1 text-nowrap" title="Open match on Chess.com">
                    <i data-lucide="external-link" class="lucide-sm"></i><span>Chess.com</span>
                </a>`
                : "";

            if (g.is_analyzed) {
                const accStr = (g.accuracy !== null && g.accuracy !== undefined) ? `${g.accuracy}% Acc` : "Reviewed";
                analysisBadge = `<span class="badge bg-success-subtle text-success border border-success-subtle fw-semibold d-inline-flex align-items-center"><i data-lucide="line-chart" class="me-1 lucide-sm"></i>${accStr}</span>`;
                actionButtons = `
                    <a href="/report/${g.game_id}" class="btn btn-sm btn-outline-primary d-inline-flex align-items-center gap-1 text-nowrap" title="View Game Performance Report">
                        <i data-lucide="pie-chart" class="lucide-sm"></i><span>Report</span>
                    </a>
                    <a href="/analysis/${g.game_id}" class="btn btn-sm btn-outline-secondary d-inline-flex align-items-center gap-1 text-nowrap" title="Open Analysis Board">
                        <i data-lucide="layout-grid" class="lucide-sm"></i><span>Board</span>
                    </a>
                `;
            } else {
                analysisBadge = `<span class="badge bg-secondary-subtle text-muted">Unanalyzed</span>`;
                actionButtons = `
                    <a href="/report/${g.game_id}?auto_review=1" class="btn btn-sm btn-success d-inline-flex align-items-center gap-1 text-nowrap" title="Run Stockfish Game Review">
                        <i data-lucide="sparkles" class="lucide-sm"></i><span>Analyze</span>
                    </a>
                    <a href="/analysis/${g.game_id}" class="btn btn-sm btn-outline-secondary d-inline-flex align-items-center gap-1 text-nowrap" title="Open Analysis Board">
                        <i data-lucide="layout-grid" class="lucide-sm"></i><span>Board</span>
                    </a>
                `;
            }

            item.innerHTML = `
                <div class="d-flex align-items-center gap-2 flex-wrap">
                    ${outcomeBadge}
                    ${sideBadge}
                    ${analysisBadge}
                    <div class="ms-1">
                        <div class="fw-semibold small text-body">
                            ${escapeHtml(g.white)} <span class="text-muted fw-normal">vs</span> ${escapeHtml(g.black)}
                        </div>
                        <div class="text-muted" style="font-size: 0.76rem;">
                            <span class="d-inline-flex align-items-center"><i data-lucide="calendar" class="me-1 lucide-sm"></i>${escapeHtml(g.date)}</span>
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

        if (window.refreshLucideIcons) window.refreshLucideIcons();
    }

    async function refreshSavedGames() {
        const loadingEl = document.getElementById("savedGamesLoading");
        if (loadingEl) loadingEl.classList.remove("d-none");

        try {
            const data = await ChessAPI.getDashboardStats({});
            allSavedGames = data.recent_games || [];
            applySavedFilters();
        } catch (err) {
            console.error("Failed to load saved games:", err);
        } finally {
            if (loadingEl) loadingEl.classList.add("d-none");
        }
    }

    function bindSavedFilters() {
        const searchInput = document.getElementById("savedSearchInput");
        const colorSelect = document.getElementById("savedColorFilter");
        const resultSelect = document.getElementById("savedResultFilter");
        const statusSelect = document.getElementById("savedStatusFilter");
        const resetBtn = document.getElementById("btnResetSavedFilters");
        const prevBtn = document.getElementById("btnPrevSavedPage");
        const nextBtn = document.getElementById("btnNextSavedPage");

        if (searchInput) {
            let timer = null;
            searchInput.addEventListener("input", (e) => {
                if (timer) clearTimeout(timer);
                timer = setTimeout(() => {
                    filterState.search = e.target.value.trim().toLowerCase();
                    currentPage = 1;
                    applySavedFilters();
                }, 200);
            });
        }

        if (colorSelect) {
            colorSelect.addEventListener("change", (e) => {
                filterState.color = e.target.value;
                currentPage = 1;
                applySavedFilters();
            });
        }

        if (resultSelect) {
            resultSelect.addEventListener("change", (e) => {
                filterState.result = e.target.value;
                currentPage = 1;
                applySavedFilters();
            });
        }

        if (statusSelect) {
            statusSelect.addEventListener("change", (e) => {
                filterState.status = e.target.value;
                currentPage = 1;
                applySavedFilters();
            });
        }

        if (resetBtn) {
            resetBtn.addEventListener("click", () => {
                filterState.search = "";
                filterState.color = "all";
                filterState.result = "all";
                filterState.status = "all";
                currentPage = 1;

                if (searchInput) searchInput.value = "";
                if (colorSelect) colorSelect.value = "all";
                if (resultSelect) resultSelect.value = "all";
                if (statusSelect) statusSelect.value = "all";
                applySavedFilters();
            });
        }

        if (prevBtn) {
            prevBtn.addEventListener("click", () => {
                if (currentPage > 1) {
                    currentPage--;
                    renderSavedGamesTable();
                }
            });
        }

        if (nextBtn) {
            nextBtn.addEventListener("click", () => {
                const totalPages = Math.max(1, Math.ceil(filteredSavedGames.length / PAGE_SIZE));
                if (currentPage < totalPages) {
                    currentPage++;
                    renderSavedGamesTable();
                }
            });
        }
    }

    function matchesResultFilter(game, wanted) {
        if (wanted === "all") return true;
        const res = (game.result || "*").trim();
        const side = (game.player_side || "white").toLowerCase();
        if (wanted === "draw") {
            return res === "1/2-1/2" || res === "0.5-0.5" || res === "1/2";
        }
        if (wanted === "win") {
            return (side === "white" && (res === "1-0" || res === "1 - 0"))
                || (side === "black" && (res === "0-1" || res === "0 - 1"));
        }
        if (wanted === "loss") {
            return (side === "white" && (res === "0-1" || res === "0 - 1"))
                || (side === "black" && (res === "1-0" || res === "1 - 0"));
        }
        return true;
    }

    function applySavedFilters() {
        filteredSavedGames = allSavedGames.filter((g) => {
            if (filterState.color !== "all" && (g.player_side || "").toLowerCase() !== filterState.color) {
                return false;
            }
            if (!matchesResultFilter(g, filterState.result)) {
                return false;
            }
            if (filterState.status === "analyzed" && !g.can_view_report) {
                return false;
            }
            if (filterState.status === "unanalyzed" && g.can_view_report) {
                return false;
            }
            if (filterState.search) {
                const haystack = [
                    g.white, g.black, g.opponent, g.opening, g.date,
                ].filter(Boolean).join(" ").toLowerCase();
                if (!haystack.includes(filterState.search)) {
                    return false;
                }
            }
            return true;
        });

        renderSavedGamesTable();
    }

    function renderSavedGamesTable() {
        const tbody = document.getElementById("analyzedGamesTableBody");
        const emptyState = document.getElementById("gamesTableEmptyState");
        const countBadge = document.getElementById("tableGamesCountBadge");
        const paginationWrap = document.getElementById("savedGamesPagination");
        const paginationInfo = document.getElementById("savedPaginationInfo");
        const prevBtn = document.getElementById("btnPrevSavedPage");
        const nextBtn = document.getElementById("btnNextSavedPage");
        if (!tbody) return;

        tbody.innerHTML = "";
        if (countBadge) {
            countBadge.textContent = String(filteredSavedGames.length);
        }

        if (!filteredSavedGames.length) {
            if (emptyState) emptyState.classList.remove("d-none");
            if (paginationWrap) paginationWrap.classList.add("d-none");
            return;
        }

        if (emptyState) emptyState.classList.add("d-none");

        const totalPages = Math.max(1, Math.ceil(filteredSavedGames.length / PAGE_SIZE));
        if (currentPage > totalPages) currentPage = totalPages;
        const startIdx = (currentPage - 1) * PAGE_SIZE;
        const pageItems = filteredSavedGames.slice(startIdx, startIdx + PAGE_SIZE);

        pageItems.forEach((g) => {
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

            const statusBadge = `<span class="badge ${g.status_badge || "bg-secondary"}">${escapeHtml(g.status || "Saved")}</span>`;
            const matchupText = `${escapeHtml(g.white || "White")} vs ${escapeHtml(g.black || "Black")}`;
            const chesscomLink = g.game_url
                ? `<a href="${escapeHtml(g.game_url)}" target="_blank" rel="noopener noreferrer" class="text-success ms-1 small" title="View on Chess.com"><i data-lucide="external-link" class="lucide-sm"></i></a>`
                : "";
            const timeControlBadge = g.time_control
                ? `<span class="badge bg-secondary-subtle text-muted small ms-1" style="font-size:0.68rem;">${escapeHtml(g.time_control)}</span>`
                : "";

            let reportBtn = "";
            if (g.can_view_report) {
                reportBtn = `
                    <a href="/report/${g.game_id}" class="btn btn-sm btn-outline-primary me-1 fw-semibold d-inline-flex align-items-center gap-1 text-nowrap" title="View Game Performance Report">
                        <i data-lucide="pie-chart" class="lucide-sm"></i><span>Report</span>
                    </a>
                `;
            } else {
                reportBtn = `
                    <a href="/report/${g.game_id}?auto_review=1" class="btn btn-sm btn-success me-1 fw-semibold d-inline-flex align-items-center gap-1 text-nowrap" title="Run Game Review">
                        <i data-lucide="sparkles" class="lucide-sm"></i><span>Analyze</span>
                    </a>
                `;
            }

            tr.innerHTML = `
                <td class="text-muted small text-nowrap">${escapeHtml(g.date)}</td>
                <td><strong class="text-body">${matchupText}</strong>${chesscomLink}${timeControlBadge}</td>
                <td>${escapeHtml(g.opponent)}</td>
                <td><span class="badge bg-secondary-subtle text-body border text-capitalize">${escapeHtml(g.player_side)}</span></td>
                <td class="small text-truncate" style="max-width: 170px;" title="${escapeHtml(g.opening)}">${escapeHtml(g.opening)}</td>
                <td><span class="badge bg-secondary-subtle text-body">${escapeHtml(g.result || "*")}</span></td>
                <td>${statusBadge}</td>
                <td>${accBadge}</td>
                <td>${blundersBadge}</td>
                <td class="text-end text-nowrap">
                    ${reportBtn}
                    <a href="/analysis/${g.game_id}" class="btn btn-sm btn-outline-secondary me-1 fw-semibold d-inline-flex align-items-center gap-1 text-nowrap" title="Open Analysis Board">
                        <i data-lucide="layout-grid" class="lucide-sm"></i><span>Board</span>
                    </a>
                    <button class="btn btn-sm btn-outline-danger btn-delete-saved-game d-inline-flex align-items-center gap-1 text-nowrap" data-game-id="${g.game_id}" title="Delete Saved Game">
                        <i data-lucide="trash-2" class="lucide-sm"></i>
                    </button>
                </td>
            `;
            tbody.appendChild(tr);
        });

        if (paginationWrap) {
            if (filteredSavedGames.length > PAGE_SIZE) {
                paginationWrap.classList.remove("d-none");
                const endIdx = Math.min(startIdx + PAGE_SIZE, filteredSavedGames.length);
                if (paginationInfo) {
                    paginationInfo.textContent = `Showing ${startIdx + 1}–${endIdx} of ${filteredSavedGames.length} games (Page ${currentPage} of ${totalPages})`;
                }
                if (prevBtn) prevBtn.disabled = currentPage <= 1;
                if (nextBtn) nextBtn.disabled = currentPage >= totalPages;
            } else {
                paginationWrap.classList.add("d-none");
            }
        }

        if (window.refreshLucideIcons) window.refreshLucideIcons();
    }

    function bindTableDelegation() {
        const tbody = document.getElementById("analyzedGamesTableBody");
        if (!tbody) return;

        tbody.addEventListener("click", async (e) => {
            const delBtn = e.target.closest(".btn-delete-saved-game");
            if (!delBtn) return;

            const gameId = delBtn.dataset.gameId;
            if (!gameId) return;

            if (!confirm("Are you sure you want to delete this saved game? This action cannot be undone.")) {
                return;
            }

            delBtn.disabled = true;
            try {
                await ChessAPI.deleteGame(gameId);
                await Promise.all([refreshSavedGames(), refreshChesscomStats()]);
            } catch (err) {
                alert(`Could not delete game: ${err.message}`);
                delBtn.disabled = false;
            }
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
