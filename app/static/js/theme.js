/**
 * Centralized Global Theme Manager (theme.js)
 * ==========================================
 * Single source of truth for Light / Dark theme across all ChessLab pages.
 * Persists immediately in localStorage ("chesslab_theme"), syncs across tabs,
 * updates Bootstrap's data-bs-theme, notifies Chart.js listeners, and
 * optionally syncs to the user's server profile in the background.
 */

(function () {
    const STORAGE_KEY = "chesslab_theme";

    function normalizeTheme(value) {
        return value === "light" ? "light" : "dark";
    }

    function readStoredTheme() {
        try {
            const stored = window.localStorage.getItem(STORAGE_KEY);
            if (stored === "light" || stored === "dark") {
                return stored;
            }
        } catch (_err) {
            // Ignore storage access errors
        }
        return normalizeTheme(document.documentElement.getAttribute("data-bs-theme"));
    }

    function writeStoredTheme(theme) {
        try {
            window.localStorage.setItem(STORAGE_KEY, theme);
        } catch (_err) {
            // Ignore storage access errors
        }
    }

    let currentPreference = readStoredTheme();

    function getChartTheme() {
        const styles = getComputedStyle(document.documentElement);
        const readVar = (name, fallback) => (styles.getPropertyValue(name) || "").trim() || fallback;
        return {
            grid: readVar("--cl-chart-grid", "rgba(255, 255, 255, 0.06)"),
            tick: readVar("--cl-chart-tick", "#94a3b8"),
            tooltipBg: readVar("--cl-tooltip-bg", "#161c24"),
            tooltipText: readVar("--cl-tooltip-text", "#f1f5f9"),
            tooltipBorder: readVar("--cl-tooltip-border", "rgba(255, 255, 255, 0.12)"),
            accent: readVar("--cl-accent", "#22c55e"),
        };
    }

    function updateThemeIcon(theme) {
        const btn = document.getElementById("themeToggleBtn");
        if (!btn) return;
        const isDark = theme === "dark";
        btn.setAttribute("title", isDark ? "Switch to light mode" : "Switch to dark mode");
        btn.setAttribute("aria-label", isDark ? "Switch to light mode" : "Switch to dark mode");
        btn.innerHTML = `<i data-lucide="${isDark ? "moon" : "sun"}" id="themeIcon"></i>`;
        if (window.refreshLucideIcons) window.refreshLucideIcons();
    }

    function applyTheme(theme, persist = true) {
        const normalized = normalizeTheme(theme);
        document.documentElement.setAttribute("data-bs-theme", normalized);
        currentPreference = normalized;
        if (persist) {
            writeStoredTheme(normalized);
        }
        updateThemeIcon(normalized);
        window.dispatchEvent(new CustomEvent("chesslab:themechange", { detail: { theme: normalized } }));
    }

    window.getChessLabChartTheme = getChartTheme;
    window.getChessLabTheme = () => currentPreference;
    window.setChessLabTheme = (theme) => applyTheme(theme, true);

    window.addEventListener("storage", (e) => {
        if (e.key === STORAGE_KEY && (e.newValue === "light" || e.newValue === "dark")) {
            applyTheme(e.newValue, false);
        }
    });

    document.addEventListener("DOMContentLoaded", () => {
        currentPreference = readStoredTheme();
        applyTheme(currentPreference, true);

        const btn = document.getElementById("themeToggleBtn");
        if (!btn) return;

        btn.addEventListener("click", () => {
            const next = currentPreference === "dark" ? "light" : "dark";
            applyTheme(next, true);

            if (window.IS_AUTHENTICATED && window.ChessAPI) {
                ChessAPI.updateProfile({ theme: next }).catch((err) => {
                    console.warn("Could not persist theme preference to server:", err);
                });
            }
        });
    });
})();
