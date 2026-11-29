const fs = require('fs');
const path = require('path');
const vm = require('vm');

// 1. Read base css
const baseCss = fs.readFileSync(path.join(__dirname, '..', 'node_modules', 'chessground', 'assets', 'chessground.base.css'), 'utf8');

// 2. Read cburnett piece css (clean standard theme)
const cburnettCss = fs.readFileSync(path.join(__dirname, '..', 'node_modules', 'chessground', 'assets', 'chessground.cburnett.css'), 'utf8');

// Helper to generate 8x8 SVG chessboard pattern
function generateBoardSvg(lightColor, darkColor) {
    const svg = `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 8 8' shape-rendering='crispEdges'><rect width='8' height='8' fill='${lightColor}'/><path d='M0 1h1v1H0zm2 0h1v1H2zm2 0h1v1H4zm2 0h1v1H6zM1 0h1v1H1zm2 0h1v1H3zm2 0h1v1H5zm2 0h1v1H7zM0 3h1v1H0zm2 0h1v1H2zm2 0h1v1H4zm2 0h1v1H6zM1 2h1v1H1zm2 0h1v1H3zm2 0h1v1H5zm2 0h1v1H7zM0 5h1v1H0zm2 0h1v1H2zm2 0h1v1H4zm2 0h1v1H6zM1 4h1v1H1zm2 0h1v1H3zm2 0h1v1H5zm2 0h1v1H7zM0 7h1v1H0zm2 0h1v1H2zm2 0h1v1H4zm2 0h1v1H6zM1 6h1v1H1zm2 0h1v1H3zm2 0h1v1H5zm2 0h1v1H7z' fill='${darkColor}'/></svg>`;
    return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

const boardThemes = {
    'classic-green': { light: '#eeeed2', dark: '#769656' },
    'walnut': { light: '#e0cbb2', dark: '#8c5a3a' },
    'emerald-marble': { light: '#ede0d4', dark: '#285e43' },
    'blue': { light: '#dee3e6', dark: '#68889e' },
    'slate': { light: '#d1d5db', dark: '#4b5563' },
    'coral': { light: '#f1d9c8', dark: '#b35d52' }
};

let boardThemeCss = `/* --- Chessground Board Themes --- */\n`;
// Default board theme
boardThemeCss += `cg-board {
    background-color: #eeeed2;
    background-image: url("${generateBoardSvg('#eeeed2', '#769656')}");
}\n`;

for (const [theme, colors] of Object.entries(boardThemes)) {
    boardThemeCss += `.cg-wrap[data-board-theme="${theme}"] cg-board,
#chessBoard[data-board-theme="${theme}"] cg-board {
    background-color: ${colors.light};
    background-image: url("${generateBoardSvg(colors.light, colors.dark)}");
}\n`;
}

// 3. Load luxury marble piece generator
const piecesCode = fs.readFileSync(path.join(__dirname, '..', 'app', 'static', 'js', 'pieces.js'), 'utf8');
const sandbox = { STAUNTON_PIECES: {}, _pieceCache: {} };
vm.runInNewContext(piecesCode + '; this.STAUNTON_PIECES = STAUNTON_PIECES; this.pieceSvg = pieceSvg;', sandbox);

const pieceRoles = [
    { type: 'P', name: 'pawn' },
    { type: 'N', name: 'knight' },
    { type: 'B', name: 'bishop' },
    { type: 'R', name: 'rook' },
    { type: 'Q', name: 'queen' },
    { type: 'K', name: 'king' }
];

let luxuryPiecesCss = `/* --- Luxury 3D Marble Piece Theme (classic) --- */\n`;
for (const p of pieceRoles) {
    for (const color of ['w', 'b']) {
        const colorName = color === 'w' ? 'white' : 'black';
        let svg = sandbox.pieceSvg(color + p.type, 'classic');
        // Clean up CSS variables for standalone data URIs
        svg = svg.replace(/var\(--piece-white-fill,\s*#fdfdfd\)/g, '#fdfdfd');
        svg = svg.replace(/var\(--piece-black-fill,\s*#282a30\)/g, '#282a30');
        svg = svg.replace(/var\(--piece-white-stroke,\s*#1e2024\)/g, '#1e2024');
        svg = svg.replace(/var\(--piece-black-stroke,\s*#0f1013\)/g, '#0f1013');
        const dataUri = `data:image/svg+xml;utf8,${encodeURIComponent(svg.trim())}`;
        luxuryPiecesCss += `.cg-wrap[data-piece-theme="classic"] piece.${p.name}.${colorName} {
    background-image: url("${dataUri}");
}\n`;
    }
}

// 4. Interactive square highlights
const interactiveCss = `
/* --- Chessground Interactive Square Highlights --- */
cg-board square.move-dest {
    background: radial-gradient(circle, rgba(34, 197, 94, 0.7) 22%, rgba(34, 197, 94, 0.8) 25%, transparent 26%);
    cursor: pointer;
    z-index: 3;
}
cg-board square.oc.move-dest {
    background: radial-gradient(circle, transparent 0%, transparent 74%, rgba(239, 68, 68, 0.8) 75%, rgba(239, 68, 68, 0.9) 100%);
    cursor: pointer;
    z-index: 3;
}
cg-board square.last-move {
    background-color: rgba(34, 197, 94, 0.28) !important;
}
cg-board square.selected {
    background-color: rgba(56, 189, 248, 0.35) !important;
}
cg-board square.check {
    background: radial-gradient(ellipse at center, rgba(239, 68, 68, 0.9) 0%, rgba(220, 38, 38, 0.6) 45%, transparent 75%) !important;
    animation: check-pulse 1s infinite alternate;
}
@keyframes check-pulse {
    0% { opacity: 0.75; }
    100% { opacity: 1; }
}

/* Custom analysis highlights */
cg-board square.blunder-square-played {
    background-color: rgba(239, 68, 68, 0.5) !important;
}
cg-board square.mistake-square-played {
    background-color: rgba(245, 158, 11, 0.5) !important;
}
cg-board square.inaccuracy-square-played {
    background-color: rgba(234, 179, 8, 0.4) !important;
}
cg-board square.best-square-played {
    background-color: rgba(34, 197, 94, 0.45) !important;
}

/* Coordinates styling */
.cg-wrap coords {
    position: absolute;
    display: flex;
    pointer-events: none;
    opacity: 0.75;
    font-size: 10px;
    font-weight: 700;
    font-family: inherit;
    color: #475569;
}
.cg-wrap coords.ranks {
    right: 3px;
    top: 0;
    flex-direction: column-reverse;
    height: 100%;
    width: 12px;
}
.cg-wrap coords.files {
    bottom: 2px;
    left: 0;
    flex-direction: row;
    width: 100%;
    height: 14px;
}
.cg-wrap coords coord {
    flex: 1 1 100%;
    display: flex;
    align-items: center;
    justify-content: center;
}
.orientation-black coords.ranks {
    flex-direction: column;
}
.orientation-black coords.files {
    flex-direction: row-reverse;
}

/* Board sizing & responsiveness */
#chessBoard {
    position: relative;
    width: 100%;
    height: 100%;
    aspect-ratio: 1 / 1;
    overflow: hidden;
    border-radius: 8px;
    box-shadow: 0 0.5rem 2rem rgba(0, 0, 0, 0.45);
}
.board-wrapper {
    position: relative;
    width: 100%;
    max-width: 480px;
    margin: 0 auto;
    aspect-ratio: 1 / 1;
    user-select: none;
}
.cg-wrap {
    width: 100%;
    height: 100%;
}
cg-container {
    width: 100% !important;
    height: 100% !important;
}
cg-board {
    border-radius: 6px;
}
`;

// Combine into chessground.css
const fullCss = `/* ==========================================================================
   Chessground Core & Theme Styles for ChessLab
   ========================================================================== */

${baseCss}

${cburnettCss}

${boardThemeCss}

${luxuryPiecesCss}

${interactiveCss}
`;

const destPath = path.join(__dirname, '..', 'app', 'static', 'css', 'chessground.css');
fs.writeFileSync(destPath, fullCss, 'utf8');
console.log('Successfully generated app/static/css/chessground.css (' + fullCss.length + ' bytes)');
