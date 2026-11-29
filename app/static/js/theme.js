/**
 * Dark / light theme toggle. Persists the choice for logged-in users via
 * the profile settings API, and falls back to an in-memory preference for
 * anonymous visitors (per-tab only; browser storage is intentionally not
 * used here to keep behavior consistent across all embedding contexts).
 */

(function () {
    let currentPreference = document.documentElement.getAttribute("data-bs-theme") || "dark";

    function updateThemeIcon(theme) {
        const btn = document.getElementById("themeToggleBtn");
        if (!btn) return;
        btn.innerHTML = `<i data-lucide="${theme === 'dark' ? 'moon' : 'sun'}" id="themeIcon"></i>`;
        if (window.refreshLucideIcons) window.refreshLucideIcons();
    }

    function applyTheme(theme) {
        document.documentElement.setAttribute("data-bs-theme", theme);
        currentPreference = theme;
        updateThemeIcon(theme);
    }

    document.addEventListener("DOMContentLoaded", () => {
        updateThemeIcon(currentPreference);
        const btn = document.getElementById("themeToggleBtn");
        if (!btn) return;

        btn.addEventListener("click", async () => {
            const next = currentPreference === "dark" ? "light" : "dark";
            applyTheme(next);

            if (window.IS_AUTHENTICATED && window.ChessAPI) {
                try {
                    await ChessAPI.updateProfile({ theme: next });
                } catch (err) {
                    console.warn("Could not persist theme preference:", err);
                }
            }
        });
    });
})();
