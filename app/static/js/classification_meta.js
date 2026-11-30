/**
 * Shared Classification Display Mapping (Single Source of Truth)
 * Used by analysis.js, report.js, report.html, and dashboard.js.
 */
(function (global) {
    "use strict";

    const CLASSIFICATION_META = {
        "Brilliant":   { key: "Brilliant",   label: "Brilliant",  symbol: "!!", color: "#1ba6a6", textColor: "#ffffff", icon: "gem" },
        "Great Move":  { key: "Great Move",  label: "Great",      symbol: "!",  color: "#3b82f6", textColor: "#ffffff", icon: "sparkles" },
        "Best":        { key: "Best",        label: "Best",       symbol: "★",  color: "#22c55e", textColor: "#ffffff", icon: "star" },
        "Excellent":   { key: "Excellent",   label: "Excellent",  symbol: "✓",  color: "#84cc16", textColor: "#ffffff", icon: "thumbs-up" },
        "Good":        { key: "Good",        label: "Good",       symbol: "✓",  color: "#a3e635", textColor: "#1e293b", icon: "check" },
        "Book Move":   { key: "Book Move",   label: "Book",       symbol: "B",  color: "#d5a450", textColor: "#ffffff", icon: "book-open" },
        "Inaccuracy":  { key: "Inaccuracy",  label: "Inaccuracy", symbol: "?!", color: "#eab308", textColor: "#1e293b", icon: "help-circle" },
        "Mistake":     { key: "Mistake",     label: "Mistake",    symbol: "?",  color: "#f97316", textColor: "#ffffff", icon: "alert-circle" },
        "Miss":        { key: "Miss",        label: "Miss",       symbol: "✗",  color: "#a855f7", textColor: "#ffffff", icon: "x" },
        "Blunder":     { key: "Blunder",     label: "Blunder",    symbol: "??", color: "#b91c1c", textColor: "#ffffff", icon: "skull" },
        "Forced Move": { key: "Forced Move", label: "Forced",     symbol: "F",  color: "#64748b", textColor: "#ffffff", icon: "lock" },
    };

    const CLASSIFICATION_ORDER = [
        "Brilliant",
        "Great Move",
        "Best",
        "Excellent",
        "Good",
        "Book Move",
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
        };
    }

    function classificationColor(label) {
        return getClassificationMeta(label).color;
    }

    function classificationAbbrev(label) {
        return getClassificationMeta(label).symbol;
    }

    const exported = {
        CLASSIFICATION_META,
        CLASSIFICATION_ORDER,
        normalizeClassificationKey,
        getClassificationMeta,
        classificationColor,
        classificationAbbrev,
    };

    if (typeof module !== "undefined" && module.exports) {
        module.exports = exported;
    }
    if (global) {
        global.CLASSIFICATION_META = CLASSIFICATION_META;
        global.CLASSIFICATION_ORDER = CLASSIFICATION_ORDER;
        global.getClassificationMeta = getClassificationMeta;
        global.classificationColor = classificationColor;
        global.classificationAbbrev = classificationAbbrev;
    }
})(typeof window !== "undefined" ? window : globalThis);
