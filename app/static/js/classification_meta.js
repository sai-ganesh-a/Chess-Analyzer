/**
 * Shared Classification Display Mapping (Single Source of Truth)
 * Used by analysis.js, report.js, report.html, dashboard.js, and main.js.
 * Matches Chess.com's move classification colors, labels, and symbols.
 */
(function (global) {
    "use strict";

    const SVG_BOOK = '<svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor" aria-hidden="true"><path d="M12 6.042A8.967 8.967 0 0 0 6 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 0 1 6 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 0 1 6-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0 0 18 18a8.967 8.967 0 0 0-6 2.292m0-14.25v14.25" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="none"/></svg>';
    const SVG_STAR = '<svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor" aria-hidden="true"><path d="M12 2.5l2.93 5.94 6.56.95-4.74 4.62 1.12 6.53L12 17.45l-5.87 3.09 1.12-6.53L2.51 9.39l6.56-.95L12 2.5z"/></svg>';
    const SVG_THUMBS_UP = '<svg viewBox="0 0 24 24" width="13" height="13" fill="currentColor" aria-hidden="true"><path d="M7 10v12H3V10h4zm2 12h8.24a2 2 0 0 0 1.97-1.66l1.16-7A2 2 0 0 0 18.4 11H14V6.5A2.5 2.5 0 0 0 11.5 4L9 10v12z"/></svg>';
    const SVG_CHECK = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg>';
    const SVG_CROSS = '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>';

    const CLASSIFICATION_META = {
        "Brilliant":   { key: "Brilliant",   label: "Brilliant",  symbol: "!!", color: "#26c2a3", textColor: "#ffffff", icon: "gem",          svg: null },
        "Great Move":  { key: "Great Move",  label: "Great",      symbol: "!",  color: "#5c8bb0", textColor: "#ffffff", icon: "alert-circle", svg: null },
        "Book Move":   { key: "Book Move",   label: "Book",       symbol: "B",  color: "#a88865", textColor: "#ffffff", icon: "book-open",    svg: SVG_BOOK },
        "Best":        { key: "Best",        label: "Best",       symbol: "★",  color: "#81b64c", textColor: "#ffffff", icon: "star",         svg: SVG_STAR },
        "Excellent":   { key: "Excellent",   label: "Excellent",  symbol: "✓✓", color: "#96bc4b", textColor: "#ffffff", icon: "thumbs-up",    svg: SVG_THUMBS_UP },
        "Good":        { key: "Good",        label: "Good",       symbol: "✓",  color: "#96af8b", textColor: "#ffffff", icon: "check",        svg: SVG_CHECK },
        "Inaccuracy":  { key: "Inaccuracy",  label: "Inaccuracy", symbol: "?!", color: "#f7c631", textColor: "#ffffff", icon: "help-circle",  svg: null },
        "Mistake":     { key: "Mistake",     label: "Mistake",    symbol: "?",  color: "#e6912c", textColor: "#ffffff", icon: "alert-circle", svg: null },
        "Miss":        { key: "Miss",        label: "Miss",       symbol: "✕",  color: "#ff7769", textColor: "#ffffff", icon: "x",            svg: SVG_CROSS },
        "Blunder":     { key: "Blunder",     label: "Blunder",    symbol: "??", color: "#ca3431", textColor: "#ffffff", icon: "x-circle",     svg: null },
        "Forced Move": { key: "Forced Move", label: "Forced",     symbol: "F",  color: "#64748b", textColor: "#ffffff", icon: "lock",         svg: null },
    };

    const CLASSIFICATION_ORDER = [
        "Brilliant",
        "Great Move",
        "Book Move",
        "Best",
        "Excellent",
        "Good",
        "Inaccuracy",
        "Mistake",
        "Miss",
        "Blunder",
        "Forced Move",
    ];

    function normalizeClassificationKey(label) {
        if (!label) return "";
        if (typeof label === "string" && label.toLowerCase() === "missed win") {
            return "Miss";
        }
        return label;
    }

    function getClassificationMeta(label) {
        const key = normalizeClassificationKey(label);
        return CLASSIFICATION_META[key] || {
            key: key || "",
            label: key || "Unclassified",
            symbol: "",
            color: "#94a3b8",
            textColor: "#ffffff",
            icon: "circle",
            svg: null,
        };
    }

    function classificationColor(label) {
        return getClassificationMeta(label).color;
    }

    function classificationAbbrev(label) {
        return getClassificationMeta(label).symbol;
    }

    function classificationIconInnerHtml(label) {
        const meta = getClassificationMeta(label);
        if (meta.svg) {
            return meta.svg;
        }
        return meta.symbol || "";
    }

    function renderClassificationCircleHtml(label, extraClass) {
        const meta = getClassificationMeta(label);
        const cls = extraClass ? `classification-circle-icon ${extraClass}` : "classification-circle-icon";
        const inner = meta.svg ? meta.svg : (meta.symbol || "");
        return `<span class="${cls}" style="background-color:${meta.color};color:${meta.textColor};" title="${meta.label}">${inner}</span>`;
    }

    const exported = {
        CLASSIFICATION_META,
        CLASSIFICATION_ORDER,
        normalizeClassificationKey,
        getClassificationMeta,
        classificationColor,
        classificationAbbrev,
        classificationIconInnerHtml,
        renderClassificationCircleHtml,
    };

    if (typeof module !== "undefined" && module.exports) {
        module.exports = exported;
    }
    if (global) {
        global.CLASSIFICATION_META = CLASSIFICATION_META;
        global.CLASSIFICATION_ORDER = CLASSIFICATION_ORDER;
        global.normalizeClassificationKey = normalizeClassificationKey;
        global.getClassificationMeta = getClassificationMeta;
        global.classificationColor = classificationColor;
        global.classificationAbbrev = classificationAbbrev;
        global.classificationIconInnerHtml = classificationIconInnerHtml;
        global.renderClassificationCircleHtml = renderClassificationCircleHtml;
    }
})(typeof window !== "undefined" ? window : globalThis);
