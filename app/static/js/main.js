/**
 * Small shared interactions for the dashboard page: delete game / favorite
 * confirmations via the REST API.
 */

document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".btn-delete-game").forEach((btn) => {
        btn.addEventListener("click", async () => {
            const gameId = btn.dataset.gameId;
            if (!confirm("Delete this saved game? This cannot be undone.")) return;
            try {
                await ChessAPI.deleteGame(gameId);
                btn.closest(".game-row")?.remove();
            } catch (err) {
                alert(`Could not delete game: ${err.message}`);
            }
        });
    });

    document.querySelectorAll(".btn-remove-favorite").forEach((btn) => {
        btn.addEventListener("click", async () => {
            const favoriteId = btn.dataset.favoriteId;
            try {
                await ChessAPI.removeFavorite(favoriteId);
                btn.closest(".favorite-row")?.remove();
            } catch (err) {
                alert(`Could not remove favorite: ${err.message}`);
            }
        });
    });

    const patternBtn = document.getElementById("btnAiPatternSummary");
    const patternStatus = document.getElementById("aiPatternStatus");
    const patternOutput = document.getElementById("aiPatternOutput");

    if (patternBtn) {
        patternBtn.addEventListener("click", async () => {
            patternBtn.disabled = true;
            const originalText = patternBtn.innerHTML;
            patternBtn.innerHTML = '<i data-lucide="loader-2" class="lucide-spin me-1"></i>Analyzing...';
            if (window.refreshLucideIcons) window.refreshLucideIcons();
            patternStatus.textContent = "Looking across your reviewed games...";
            patternStatus.className = "small text-muted mb-2";
            patternOutput.innerHTML = "";

            try {
                const result = await ChessAPI.aiPatternSummary(15);
                const stats = result.stats;
                const counts = stats.classification_counts || {};
                const badgeColors = {
                    Brilliant: "#26c2a3", "Great Move": "#5b9bd5", Best: "#8fce00",
                    Excellent: "#a9d751", Good: "#c9d94a", "Book Move": "#b58863",
                    Inaccuracy: "#f5c542", Mistake: "#f28c28", Blunder: "#e03c3c",
                    Miss: "#e07c3c", "Forced Move": "#9e9e9e",
                };
                const badges = Object.entries(counts)
                    .map(([label, count]) => `<span class="classification-badge me-1" style="background-color:${badgeColors[label] || "#9e9e9e"};">${escapeHtmlLocal(label)}: ${count}</span>`)
                    .join(" ");
                const paragraphs = result.summary
                    .split(/\n{2,}/)
                    .map((p) => `<p>${escapeHtmlLocal(p.trim())}</p>`)
                    .join("");

                patternOutput.innerHTML = `
                    <div class="text-muted mb-2">Based on ${stats.games_analyzed} reviewed game(s), ${stats.total_moves_analyzed} moves.</div>
                    <div class="mb-2">${badges}</div>
                    <div>${paragraphs}</div>
                `;
                patternStatus.textContent = "";
            } catch (err) {
                patternStatus.textContent = err.message;
                patternStatus.className = "small text-danger mb-2";
            } finally {
                patternBtn.disabled = false;
                patternBtn.innerHTML = originalText;
            }
        });
    }

    function escapeHtmlLocal(str) {
        const div = document.createElement("div");
        div.textContent = str == null ? "" : String(str);
        return div.innerHTML;
    }
});
