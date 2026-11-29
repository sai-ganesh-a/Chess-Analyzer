/**
 * Global Lucide icon initialization helper
 * Provides safe, scoped icon generation without CPU-heavy mutation loops.
 */
(function() {
    function refreshLucideIcons(root) {
        if (!window.lucide || typeof window.lucide.createIcons !== 'function') return;
        
        try {
            const options = {
                attrs: {
                    'stroke-width': 1.85,
                    class: 'lucide-icon inline-block'
                }
            };
            if (root && root.nodeType === 1) {
                options.root = root;
            }
            window.lucide.createIcons(options);
        } catch (e) {
            // Fallback for standalone builds without root parameter
            try {
                window.lucide.createIcons({
                    attrs: {
                        'stroke-width': 1.85,
                        class: 'lucide-icon inline-block'
                    }
                });
            } catch (err) {
                // Silently ignore
            }
        }
    }

    window.refreshLucideIcons = refreshLucideIcons;

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => refreshLucideIcons(document));
    } else {
        refreshLucideIcons(document);
    }
})();
