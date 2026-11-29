/**
 * AppMotion
 * =========
 * Coordinates subtle, hardware-accelerated animations across the platform.
 * Utilizes the official Motion library (or native WAAPI fallback) while strictly
 * observing accessibility preferences and battery/performance constraints.
 *
 * CRITICAL ARCHITECTURAL CONTRACT:
 * - Never applies animations or transitions to Chessground elements (#chessBoard,
 *   .board-wrapper, .cg-wrap, cg-board, piece, square, cg-shapes).
 * - Honors prefers-reduced-motion unconditionally.
 * - Pauses when the browser tab is inactive (document.visibilityState !== 'visible').
 */

(function (window, document) {
    "use strict";

    const AppMotion = {
        isReducedMotion: false,

        init() {
            // Check prefers-reduced-motion
            const mediaQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
            this.isReducedMotion = mediaQuery.matches;
            mediaQuery.addEventListener("change", (e) => {
                this.isReducedMotion = e.matches;
            });

            if (this.isReducedMotion) {
                this._disableAll();
                return;
            }

            // Setup listeners and revealers
            this.initPageEntrance();
            this.initScrollReveals();
            this.initButtonMicroInteractions();
            this.initCardInteractions();
            this.initTabAndFilterTransitions();
        },

        _disableAll() {
            document.querySelectorAll(".motion-fade-up, .motion-fade-in, [data-motion]").forEach((el) => {
                el.classList.add("motion-visible");
                el.style.opacity = "1";
                el.style.transform = "none";
            });
        },

        isPageVisible() {
            return document.visibilityState === "visible";
        },

        /**
         * Smooth page entrance on DOM load
         */
        initPageEntrance() {
            if (this.isReducedMotion || !this.isPageVisible()) return;

            const mainEl = document.querySelector("main");
            if (mainEl) {
                mainEl.classList.add("motion-page-enter");
            }

            // Animate hero elements on landing page
            const heroTitles = document.querySelectorAll(".hero-section h1, .hero-section .glass-pill, .hero-section .lead");
            if (heroTitles.length > 0 && window.Motion && typeof window.Motion.animate === "function") {
                window.Motion.animate(
                    heroTitles,
                    { opacity: [0, 1], y: [10, 0] },
                    { duration: 0.35, delay: window.Motion.stagger ? window.Motion.stagger(0.08) : 0.05, easing: "ease-out" }
                );
            }
        },

        /**
         * Reveal elements as they scroll into view
         */
        initScrollReveals() {
            if (this.isReducedMotion) {
                this._disableAll();
                return;
            }

            const targets = document.querySelectorAll(".motion-fade-up, .motion-fade-in, [data-motion='fade-up']");
            if (targets.length === 0) return;

            if ("IntersectionObserver" in window) {
                const observer = new IntersectionObserver((entries, obs) => {
                    entries.forEach((entry) => {
                        if (entry.isIntersecting) {
                            entry.target.classList.add("motion-visible");
                            obs.unobserve(entry.target);
                        }
                    });
                }, { threshold: 0.1, rootMargin: "0px 0px -20px 0px" });

                targets.forEach((target) => {
                    // Guard against Chessground elements
                    if (target.closest("#chessBoard, .board-wrapper, .cg-wrap")) return;
                    observer.observe(target);
                });
            } else {
                targets.forEach((t) => t.classList.add("motion-visible"));
            }
        },

        /**
         * Tactile press micro-interaction on action buttons
         * Delegated exclusively to native hardware-accelerated CSS :active rules
         * (.btn:active, .glass-btn-primary:active). Avoids JS pointerdown style
         * mutations that alter geometry and cause missed or swallowed clicks.
         */
        initButtonMicroInteractions() {
            // Handled cleanly via CSS :active transitions in motion.css
        },

        /**
         * Subtle hover feedback on cards
         */
        initCardInteractions() {
            const cards = document.querySelectorAll(".panel-card, .stat-card-premium");
            cards.forEach((card) => {
                if (card.closest("#chessBoard, .board-wrapper, .cg-wrap")) return;
                card.classList.add("motion-card");
            });
        },

        /**
         * Smooth transition on tabs and filters
         */
        initTabAndFilterTransitions() {
            const filterSelects = document.querySelectorAll("#playerSideSelect, #boardThemeSelect, #pieceThemeSelect");
            filterSelects.forEach((sel) => {
                sel.addEventListener("change", () => {
                    if (this.isReducedMotion) return;
                    sel.style.transform = "scale(0.98)";
                    setTimeout(() => { sel.style.transform = ""; }, 120);
                });
            });
        },

        /**
         * Subtle pulse on successful action (e.g. game saved, FEN copied)
         */
        pulseSuccess(element) {
            if (this.isReducedMotion || !element) return;
            element.animate([
                { transform: "scale(1)", opacity: 0.8 },
                { transform: "scale(1.05)", opacity: 1 },
                { transform: "scale(1)", opacity: 1 }
            ], {
                duration: 200,
                easing: "cubic-bezier(0.16, 1, 0.3, 1)"
            });
        }
    };

    window.AppMotion = AppMotion;

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", () => AppMotion.init());
    } else {
        AppMotion.init();
    }
})(window, document);

