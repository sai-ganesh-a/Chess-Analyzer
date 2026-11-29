/**
 * Luxury Marble Alabaster & Emerald Staunton Chess Piece Glyphs
 * ==============================================================
 * Crafted to match the luxury Alabaster Ivory (White) and Emerald Malachite (Black)
 * sculpted marble aesthetic, complete with multi-stop radial/linear stone gradients,
 * specular marble highlights, polished brass/gold accents, and 3D depth shadows.
 */

const STAUNTON_PIECES = {
    // Pawn
    P: (fill, stroke, isWhite) => {
        const id = isWhite ? "wP" : "bP";
        const strokeColor = isWhite ? "#967b5f" : "#0d2116";
        return `
        <svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
            <defs>
                <linearGradient id="${id}Grad" x1="20%" y1="0%" x2="80%" y2="100%">
                    ${isWhite ? `
                        <stop offset="0%" stop-color="#ffffff"/>
                        <stop offset="30%" stop-color="#faf2e5"/>
                        <stop offset="70%" stop-color="#eddac0"/>
                        <stop offset="100%" stop-color="#d6b99b"/>
                    ` : `
                        <stop offset="0%" stop-color="#3d825c"/>
                        <stop offset="25%" stop-color="#286043"/>
                        <stop offset="70%" stop-color="#18412c"/>
                        <stop offset="100%" stop-color="#0e261a"/>
                    `}
                </linearGradient>
                <linearGradient id="${id}Gold" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stop-color="#dfba5b"/>
                    <stop offset="50%" stop-color="#faeb9e"/>
                    <stop offset="100%" stop-color="#b68924"/>
                </linearGradient>
                <linearGradient id="${id}Sheen" x1="0%" y1="0%" x2="0%" y2="100%">
                    <stop offset="0%" stop-color="rgba(255,255,255,${isWhite ? '0.85' : '0.5'})"/>
                    <stop offset="100%" stop-color="rgba(255,255,255,0.0)"/>
                </linearGradient>
            </defs>
            <g>
                <!-- Head Orb -->
                <circle cx="50" cy="27" r="12.5" fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.5"/>
                <!-- Head Specular Highlight -->
                <ellipse cx="46" cy="22" rx="4" ry="2.2" transform="rotate(-30 46 22)" fill="url(#${id}Sheen)"/>
                <path d="M43 23 A7.5 7.5 0 0 1 53 19" stroke="rgba(255,255,255,${isWhite ? '0.9' : '0.45'})" stroke-width="1.8" fill="none" stroke-linecap="round"/>
                
                <!-- Collar Tier -->
                <path d="M36 41 C41 38.5 59 38.5 64 41 C62 44.5 38 44.5 36 41 Z" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="2"/>
                
                <!-- Stem / Waist -->
                <path d="M41 43 C41 55 35 68 31 76 L69 76 C65 68 59 55 59 43 Z" fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.6" stroke-linejoin="round"/>
                <!-- Body Contour Highlight -->
                <path d="M44 48 C44 56 40 67 37 72" stroke="rgba(255,255,255,${isWhite ? '0.6' : '0.35'})" stroke-width="1.8" fill="none" stroke-linecap="round"/>
                
                <!-- Upper Base Tier -->
                <rect x="29" y="76" width="42" height="5" rx="1.5" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="2"/>
                <!-- Pedestal -->
                <path d="M25 81 L75 81 C75 81 77 86 73 86 L27 86 C23 86 25 81 25 81 Z" fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.6"/>
                <!-- Bottom Gold Trim Inlay -->
                <line x1="28" y1="84.5" x2="72" y2="84.5" stroke="url(#${id}Gold)" stroke-width="1.8" stroke-linecap="round"/>
            </g>
        </svg>`;
    },

    // Rook (Castle)
    R: (fill, stroke, isWhite) => {
        const id = isWhite ? "wR" : "bR";
        const strokeColor = isWhite ? "#967b5f" : "#0d2116";
        return `
        <svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
            <defs>
                <linearGradient id="${id}Grad" x1="20%" y1="0%" x2="80%" y2="100%">
                    ${isWhite ? `
                        <stop offset="0%" stop-color="#ffffff"/>
                        <stop offset="30%" stop-color="#faf2e5"/>
                        <stop offset="70%" stop-color="#eddac0"/>
                        <stop offset="100%" stop-color="#d6b99b"/>
                    ` : `
                        <stop offset="0%" stop-color="#3d825c"/>
                        <stop offset="25%" stop-color="#286043"/>
                        <stop offset="70%" stop-color="#18412c"/>
                        <stop offset="100%" stop-color="#0e261a"/>
                    `}
                </linearGradient>
                <linearGradient id="${id}Gold" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stop-color="#dfba5b"/>
                    <stop offset="50%" stop-color="#faeb9e"/>
                    <stop offset="100%" stop-color="#b68924"/>
                </linearGradient>
            </defs>
            <g>
                <!-- Crenellations (Battlements) -->
                <path d="M27 20 L27 34 L34 34 L34 26 L44 26 L44 34 L56 34 L56 26 L66 26 L66 34 L73 34 L73 20 Z"
                      fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.6" stroke-linejoin="round"/>
                <!-- Gold Accent on Crenellation Tops -->
                <line x1="28" y1="21" x2="33" y2="21" stroke="url(#${id}Gold)" stroke-width="2"/>
                <line x1="45" y1="27" x2="55" y2="27" stroke="url(#${id}Gold)" stroke-width="2"/>
                <line x1="67" y1="21" x2="72" y2="21" stroke="url(#${id}Gold)" stroke-width="2"/>
                
                <!-- Parapet Shelf -->
                <rect x="25" y="34" width="50" height="6" rx="1.5" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="2"/>
                
                <!-- Tower Shaft (Tapered) -->
                <path d="M31 40 L35 73 L65 73 L69 40 Z" fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.6"/>
                <!-- Tower Specular Highlight -->
                <path d="M35 44 L37 70" stroke="rgba(255,255,255,${isWhite ? '0.75' : '0.4'})" stroke-width="2.2" stroke-linecap="round"/>
                
                <!-- Arrow Slit Window with Gold Sill -->
                <line x1="50" y1="48" x2="50" y2="61" stroke="${strokeColor}" stroke-width="3" stroke-linecap="round"/>
                <line x1="46" y1="54" x2="54" y2="54" stroke="url(#${id}Gold)" stroke-width="2.5" stroke-linecap="round"/>
                
                <!-- Base Trim Tier -->
                <rect x="28" y="73" width="44" height="5" rx="1.5" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="2"/>
                <!-- Pedestal -->
                <path d="M23 78 L77 78 C77 78 79 86 75 86 L25 86 C21 86 23 78 23 78 Z" fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.6"/>
                <line x1="26" y1="83.5" x2="74" y2="83.5" stroke="url(#${id}Gold)" stroke-width="1.8"/>
            </g>
        </svg>`;
    },

    // Knight
    N: (fill, stroke, isWhite) => {
        const id = isWhite ? "wN" : "bN";
        const strokeColor = isWhite ? "#967b5f" : "#0d2116";
        return `
        <svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
            <defs>
                <linearGradient id="${id}Grad" x1="20%" y1="0%" x2="80%" y2="100%">
                    ${isWhite ? `
                        <stop offset="0%" stop-color="#ffffff"/>
                        <stop offset="30%" stop-color="#faf2e5"/>
                        <stop offset="70%" stop-color="#eddac0"/>
                        <stop offset="100%" stop-color="#d6b99b"/>
                    ` : `
                        <stop offset="0%" stop-color="#3d825c"/>
                        <stop offset="25%" stop-color="#286043"/>
                        <stop offset="70%" stop-color="#18412c"/>
                        <stop offset="100%" stop-color="#0e261a"/>
                    `}
                </linearGradient>
                <linearGradient id="${id}Gold" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stop-color="#dfba5b"/>
                    <stop offset="50%" stop-color="#faeb9e"/>
                    <stop offset="100%" stop-color="#b68924"/>
                </linearGradient>
            </defs>
            <g>
                <!-- Main Classical Sculpted Stallion Silhouette -->
                <path d="M33 80 
                         C31 72 27 60 28 47 
                         C29 38 35 27 46 20
                         C48 16 52 14 55 16
                         C56 19 55 23 57 24
                         C63 21 72 26 74 34
                         C75 40 71 47 67 49
                         C69 52 72 55 70 59
                         C68 62 61 63 56 61
                         C58 66 61 73 66 80 Z"
                      fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.6" stroke-linejoin="round"/>
                
                <!-- Arching Mane Ridges with Gold Edges -->
                <path d="M36 29 C40 33 40 40 35 44" stroke="url(#${id}Gold)" stroke-width="2.5" fill="none" stroke-linecap="round"/>
                <path d="M33 46 C37 50 37 57 32 61" stroke="url(#${id}Gold)" stroke-width="2.5" fill="none" stroke-linecap="round"/>
                <path d="M31 63 C35 67 35 73 31 76" stroke="url(#${id}Gold)" stroke-width="2.5" fill="none" stroke-linecap="round"/>
                
                <!-- Arched Neck Specular Highlight -->
                <path d="M43 28 C47 36 50 48 51 58" stroke="rgba(255,255,255,${isWhite ? '0.75' : '0.4'})" stroke-width="2" fill="none" stroke-linecap="round"/>
                
                <!-- Sculpted Ear -->
                <path d="M52 16 L56 24 L50 22 Z" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="1.5"/>
                
                <!-- Eye with High-Gloss Specular -->
                <ellipse cx="60" cy="34" rx="2.5" ry="3.5" fill="${strokeColor}"/>
                <circle cx="59.5" cy="33" r="1" fill="#ffffff"/>
                
                <!-- Nostril & Muzzle Line -->
                <circle cx="67" cy="46" r="1.6" fill="${strokeColor}"/>
                <path d="M60 52 C65 52 68 50 71 47" stroke="${strokeColor}" stroke-width="2" fill="none" stroke-linecap="round"/>
                <path d="M50 63 C46 68 45 74 46 79" stroke="rgba(255,255,255,${isWhite ? '0.5' : '0.3'})" stroke-width="1.8" fill="none"/>
                
                <!-- Pedestal -->
                <rect x="27" y="80" width="45" height="5" rx="1.5" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="2"/>
                <path d="M23 85 L77 85 C77 85 78 88 74 88 L26 88 C22 88 23 85 23 85 Z" fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.6"/>
            </g>
        </svg>`;
    },

    // Bishop
    B: (fill, stroke, isWhite) => {
        const id = isWhite ? "wB" : "bB";
        const strokeColor = isWhite ? "#967b5f" : "#0d2116";
        return `
        <svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
            <defs>
                <linearGradient id="${id}Grad" x1="20%" y1="0%" x2="80%" y2="100%">
                    ${isWhite ? `
                        <stop offset="0%" stop-color="#ffffff"/>
                        <stop offset="30%" stop-color="#faf2e5"/>
                        <stop offset="70%" stop-color="#eddac0"/>
                        <stop offset="100%" stop-color="#d6b99b"/>
                    ` : `
                        <stop offset="0%" stop-color="#3d825c"/>
                        <stop offset="25%" stop-color="#286043"/>
                        <stop offset="70%" stop-color="#18412c"/>
                        <stop offset="100%" stop-color="#0e261a"/>
                    `}
                </linearGradient>
                <linearGradient id="${id}Gold" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stop-color="#dfba5b"/>
                    <stop offset="50%" stop-color="#faeb9e"/>
                    <stop offset="100%" stop-color="#b68924"/>
                </linearGradient>
            </defs>
            <g>
                <!-- Small Gold Finial Ball -->
                <circle cx="50" cy="15" r="4.5" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="2"/>
                <circle cx="48.5" cy="13.5" r="1.2" fill="#ffffff"/>
                
                <!-- Mitre / Head -->
                <path d="M50 20 
                         C64 26 69 44 64 57 
                         C60 66 57 69 50 71 
                         C43 69 40 66 36 57 
                         C31 44 36 26 50 20 Z" 
                      fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.6" stroke-linejoin="round"/>
                
                <!-- Characteristic Bishop Cleft (Slash) -->
                <path d="M42 31 L58 46" stroke="${strokeColor}" stroke-width="3.2" stroke-linecap="round"/>
                <path d="M43 32 L57 45" stroke="url(#${id}Gold)" stroke-width="1.8" stroke-linecap="round"/>
                
                <!-- Mitre Specular Contour -->
                <path d="M40 34 C36 44 39 56 46 64" stroke="rgba(255,255,255,${isWhite ? '0.75' : '0.4'})" stroke-width="2" fill="none" stroke-linecap="round"/>
                
                <!-- Collar Ring -->
                <rect x="36" y="70" width="28" height="5" rx="1.5" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="2"/>
                <!-- Waist to Base Flange -->
                <path d="M38 75 L31 80 L69 80 L62 75 Z" fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.6"/>
                <!-- Base Pedestal -->
                <path d="M25 80 L75 80 C75 80 77 86 73 86 L27 86 C23 86 25 80 25 80 Z" fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.6"/>
                <line x1="28" y1="84" x2="72" y2="84" stroke="url(#${id}Gold)" stroke-width="1.8"/>
            </g>
        </svg>`;
    },

    // Queen
    Q: (fill, stroke, isWhite) => {
        const id = isWhite ? "wQ" : "bQ";
        const strokeColor = isWhite ? "#967b5f" : "#0d2116";
        return `
        <svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
            <defs>
                <linearGradient id="${id}Grad" x1="20%" y1="0%" x2="80%" y2="100%">
                    ${isWhite ? `
                        <stop offset="0%" stop-color="#ffffff"/>
                        <stop offset="30%" stop-color="#faf2e5"/>
                        <stop offset="70%" stop-color="#eddac0"/>
                        <stop offset="100%" stop-color="#d6b99b"/>
                    ` : `
                        <stop offset="0%" stop-color="#3d825c"/>
                        <stop offset="25%" stop-color="#286043"/>
                        <stop offset="70%" stop-color="#18412c"/>
                        <stop offset="100%" stop-color="#0e261a"/>
                    `}
                </linearGradient>
                <linearGradient id="${id}Gold" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stop-color="#dfba5b"/>
                    <stop offset="50%" stop-color="#faeb9e"/>
                    <stop offset="100%" stop-color="#b68924"/>
                </linearGradient>
            </defs>
            <g>
                <!-- Coronet Jewels / Pearls (Gold with white catchlight) -->
                <circle cx="24" cy="24" r="3.5" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="1.8"/>
                <circle cx="37" cy="18" r="3.5" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="1.8"/>
                <circle cx="50" cy="15" r="4.2" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="2"/>
                <circle cx="63" cy="18" r="3.5" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="1.8"/>
                <circle cx="76" cy="24" r="3.5" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="1.8"/>
                
                <!-- Coronet Crown Body with flared points -->
                <path d="M25 28 L30 46 L37 22 L42 46 L50 19 L58 46 L63 22 L70 46 L75 28 C74 52 68 56 64 61 L36 61 C32 56 26 52 25 28 Z"
                      fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.6" stroke-linejoin="round"/>
                
                <!-- Crown Circlet Band -->
                <rect x="30" y="58" width="40" height="6" rx="1.5" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="2"/>
                <circle cx="40" cy="61" r="1.5" fill="${strokeColor}"/>
                <circle cx="50" cy="61" r="1.5" fill="${strokeColor}"/>
                <circle cx="60" cy="61" r="1.5" fill="${strokeColor}"/>
                
                <!-- Flowing Robe Body -->
                <path d="M34 64 L29 76 L71 76 L66 64 Z" fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.6"/>
                <!-- Fluted Robe Ribs with Gold/Specular -->
                <line x1="43" y1="65" x2="41" y2="75" stroke="rgba(255,255,255,${isWhite ? '0.7' : '0.35'})" stroke-width="2"/>
                <line x1="57" y1="65" x2="59" y2="75" stroke="rgba(255,255,255,${isWhite ? '0.7' : '0.35'})" stroke-width="2"/>
                
                <!-- Upper Pedestal -->
                <rect x="27" y="76" width="46" height="5" rx="1.5" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="2"/>
                <!-- Wide Base -->
                <path d="M22 81 L78 81 C78 81 80 87 76 87 L24 87 C20 87 22 81 22 81 Z" fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.6"/>
                <line x1="25" y1="84.5" x2="75" y2="84.5" stroke="url(#${id}Gold)" stroke-width="1.8"/>
            </g>
        </svg>`;
    },

    // King
    K: (fill, stroke, isWhite) => {
        const id = isWhite ? "wK" : "bK";
        const strokeColor = isWhite ? "#967b5f" : "#0d2116";
        return `
        <svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
            <defs>
                <linearGradient id="${id}Grad" x1="20%" y1="0%" x2="80%" y2="100%">
                    ${isWhite ? `
                        <stop offset="0%" stop-color="#ffffff"/>
                        <stop offset="30%" stop-color="#faf2e5"/>
                        <stop offset="70%" stop-color="#eddac0"/>
                        <stop offset="100%" stop-color="#d6b99b"/>
                    ` : `
                        <stop offset="0%" stop-color="#3d825c"/>
                        <stop offset="25%" stop-color="#286043"/>
                        <stop offset="70%" stop-color="#18412c"/>
                        <stop offset="100%" stop-color="#0e261a"/>
                    `}
                </linearGradient>
                <linearGradient id="${id}Gold" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stop-color="#dfba5b"/>
                    <stop offset="50%" stop-color="#faeb9e"/>
                    <stop offset="100%" stop-color="#b68924"/>
                </linearGradient>
            </defs>
            <g>
                <!-- Imperial Cross Finial in Polished Gold -->
                <path d="M50 8 L50 24 M42 15 L58 15" stroke="url(#${id}Gold)" stroke-width="3.5" stroke-linecap="square"/>
                <circle cx="50" cy="8" r="1.8" fill="#ffffff"/>
                
                <!-- Crown Dome Arches -->
                <path d="M30 33 C30 25 40 24 50 24 C60 24 70 25 70 33 C72 45 68 53 65 58 L35 58 C32 53 28 45 30 33 Z"
                      fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.6" stroke-linejoin="round"/>
                
                <!-- Cross Ribs & Highlights -->
                <path d="M50 24 L50 58" stroke="url(#${id}Gold)" stroke-width="2.2"/>
                <path d="M36 34 Q50 42 64 34" stroke="${strokeColor}" stroke-width="2" fill="none"/>
                
                <!-- Regal Headband with Jewels -->
                <rect x="28" y="58" width="44" height="6" rx="1.5" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="2"/>
                <polygon points="36,61 38,59 40,61 38,63" fill="${strokeColor}"/>
                <polygon points="48,61 50,59 52,61 50,63" fill="${strokeColor}"/>
                <polygon points="60,61 62,59 64,61 62,63" fill="${strokeColor}"/>
                
                <!-- Robe Torso -->
                <path d="M33 64 L28 76 L72 76 L67 64 Z" fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.6"/>
                <!-- Robe folds -->
                <line x1="43" y1="65" x2="41" y2="75" stroke="rgba(255,255,255,${isWhite ? '0.7' : '0.35'})" stroke-width="2"/>
                <line x1="57" y1="65" x2="59" y2="75" stroke="rgba(255,255,255,${isWhite ? '0.7' : '0.35'})" stroke-width="2"/>
                
                <!-- Base Tier 1 -->
                <rect x="26" y="76" width="48" height="5" rx="1.5" fill="url(#${id}Gold)" stroke="${strokeColor}" stroke-width="2"/>
                <!-- Base Tier 2 (Pedestal) -->
                <path d="M21 81 L79 81 C79 81 81 87 76 87 L24 87 C19 87 21 81 21 81 Z" fill="url(#${id}Grad)" stroke="${strokeColor}" stroke-width="2.6"/>
                <line x1="25" y1="84.5" x2="75" y2="84.5" stroke="url(#${id}Gold)" stroke-width="1.8"/>
            </g>
        </svg>`;
    },
};

const _pieceCache = {};

/**
 * Return an inline SVG string for a piece code like 'wP', 'bK'.
 * Supports custom theme styling through CSS custom variables or defaults.
 */
function pieceSvg(pieceCode, theme = "classic") {
    if (!pieceCode || pieceCode.length < 2) return "";
    const key = `${pieceCode}_${theme}`;
    if (_pieceCache[key]) return _pieceCache[key];

    const color = pieceCode[0]; // 'w' or 'b'
    const type = pieceCode[1].toUpperCase(); // P, N, B, R, Q, K
    const isWhite = color === "w";

    // Theme-driven CSS variables with rich, balanced defaults
    const fillVar = isWhite ? "var(--piece-white-fill, #fdfdfd)" : "var(--piece-black-fill, #282a30)";
    const strokeVar = isWhite ? "var(--piece-white-stroke, #1e2024)" : "var(--piece-black-stroke, #0f1013)";

    const builder = STAUNTON_PIECES[type];
    const svg = builder ? builder(fillVar, strokeVar, isWhite) : "";
    _pieceCache[key] = svg;
    return svg;
}
