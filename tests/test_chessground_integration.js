/**
 * Comprehensive Chessground & Chess Rules Integration Test Suite
 * ==============================================================
 * Validates that:
 * 1. Chessground integration initializes cleanly without DOM errors.
 * 2. chess.js remains the authoritative rules engine.
 * 3. All legal moves, special moves (castling, en passant, promotion),
 *    checks, checkmates, stalemates, and illegal move rejections work properly.
 * 4. Undo/redo, history branching, flipping, and FEN/PGN export work flawlessly.
 */

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

// Mock a lightweight browser DOM environment for Chessground & ChessBoardUI
class MockClassList {
    constructor() {
        this._classes = new Set();
    }
    add(...names) { names.forEach(n => this._classes.add(n)); }
    remove(...names) { names.forEach(n => this._classes.delete(n)); }
    contains(name) { return this._classes.has(name); }
    toggle(name, force) {
        if (force === true) {
            this._classes.add(name);
            return true;
        } else if (force === false) {
            this._classes.delete(name);
            return false;
        }
        if (this._classes.has(name)) {
            this._classes.delete(name);
            return false;
        } else {
            this._classes.add(name);
            return true;
        }
    }
}

class MockElement {
    constructor(tagName = 'div') {
        this.tagName = tagName.toUpperCase();
        this.children = [];
        this.parentElement = null;
        this.classList = new MockClassList();
        this.dataset = {};
        this.style = {};
        this.attributes = {};
        this.innerHTML = '';
        this.textContent = '';
        this.eventListeners = {};
    }

    appendChild(child) {
        child.parentElement = this;
        this.children.push(child);
        return child;
    }

    removeChild(child) {
        const idx = this.children.indexOf(child);
        if (idx !== -1) {
            this.children.splice(idx, 1);
            child.parentElement = null;
        }
        return child;
    }

    insertBefore(newNode, refNode) {
        const idx = this.children.indexOf(refNode);
        if (idx !== -1) {
            this.children.splice(idx, 0, newNode);
        } else {
            this.children.push(newNode);
        }
        newNode.parentElement = this;
        return newNode;
    }

    get firstChild() {
        return this.children[0] || null;
    }

    get nextSibling() {
        if (!this.parentElement) return null;
        const siblings = this.parentElement.children;
        const idx = siblings.indexOf(this);
        return (idx !== -1 && idx + 1 < siblings.length) ? siblings[idx + 1] : null;
    }

    addEventListener(event, handler) {
        this.eventListeners[event] = this.eventListeners[event] || [];
        this.eventListeners[event].push(handler);
    }

    removeEventListener(event, handler) {
        if (!this.eventListeners[event]) return;
        this.eventListeners[event] = this.eventListeners[event].filter(h => h !== handler);
    }

    setAttribute(key, val) {
        this.attributes[key] = String(val);
    }

    getAttribute(key) {
        return this.attributes[key] || null;
    }

    getBoundingClientRect() {
        return { top: 0, left: 0, width: 400, height: 400, right: 400, bottom: 400 };
    }

    querySelector(sel) {
        return new MockElement(sel);
    }
    querySelectorAll() { return []; }
}

const documentMock = {
    createElement(tag) { return new MockElement(tag); },
    createElementNS(ns, tag) { return new MockElement(tag); },
    getElementById(id) {
        if (!this._elements[id]) {
            this._elements[id] = new MockElement('div');
            this._elements[id].id = id;
        }
        return this._elements[id];
    },
    addEventListener() {},
    removeEventListener() {},
    body: new MockElement('body'),
    _elements: {}
};

const windowMock = {
    document: documentMock,
    devicePixelRatio: 1,
    addEventListener() {},
    removeEventListener() {},
    requestAnimationFrame(cb) { return setTimeout(cb, 0); },
    cancelAnimationFrame(id) { clearTimeout(id); },
    performance: { now: () => Date.now() },
    setTimeout,
    clearTimeout
};

const { performance } = require('perf_hooks');

// Set up VM context
const context = {
    window: windowMock,
    document: documentMock,
    navigator: { userAgent: 'Node' },
    performance,
    requestAnimationFrame: (cb) => setTimeout(cb, 0),
    cancelAnimationFrame: (id) => clearTimeout(id),
    setTimeout,
    clearTimeout,
    console,
    Map,
    Set,
    Array,
    Object,
    Math,
    String,
    parseInt,
    parseFloat,
    Date
};
context.global = context;

// Load chess.js
const chessCode = fs.readFileSync(path.join(__dirname, '..', 'node_modules', 'chess.js', 'chess.js'), 'utf8');
vm.runInNewContext(chessCode, context);
assert.strictEqual(typeof context.Chess, 'function', 'chess.js loaded successfully');

// Load chessground
const cgCode = fs.readFileSync(path.join(__dirname, '..', 'app', 'static', 'vendor', 'chessground.min.js'), 'utf8');
vm.runInNewContext(cgCode, context);
const cgFn = context.Chessground || (context.window && context.window.Chessground);
assert.strictEqual(typeof cgFn, 'function', 'Chessground loaded successfully');
context.Chessground = cgFn;

// Load board.js
const boardCode = fs.readFileSync(path.join(__dirname, '..', 'app', 'static', 'js', 'board.js'), 'utf8');
vm.runInNewContext(boardCode + '; this.ChessBoardUI = ChessBoardUI; if (this.window) this.window.ChessBoardUI = ChessBoardUI;', context);
assert.strictEqual(typeof context.ChessBoardUI, 'function', 'ChessBoardUI loaded successfully');

console.log('✓ All libraries loaded and parsed without syntax or execution errors.');

// -----------------------------------------------------------------------------
// Test 1: Board renders correctly and starts at standard initial position
// -----------------------------------------------------------------------------
const container = documentMock.getElementById('chessBoard');
const board = new context.ChessBoardUI('chessBoard', {
    boardTheme: 'walnut',
    pieceTheme: 'classic'
});

assert.strictEqual(board.getFen(), 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1');
assert.strictEqual(board.historyIndex, 0);
assert.strictEqual(board.isGameOver(), false);
console.log('✓ Test 1 Passed: Board renders with initial standard chess position.');

// -----------------------------------------------------------------------------
// Test 2: Legal move execution via chess.js & Chessground synchronization
// -----------------------------------------------------------------------------
let moveEmitted = null;
board.onMove = (m) => { moveEmitted = m; };

// Play 1. e4
board._handleCgMove('e2', 'e4');
assert.strictEqual(board.chess.turn(), 'b');
assert.strictEqual(moveEmitted.san, 'e4');
assert.strictEqual(moveEmitted.uci, 'e2e4');
assert.strictEqual(board.history.length, 2);
assert.strictEqual(board.historyIndex, 1);
assert.strictEqual(board.lastMove.from, 'e2');
assert.strictEqual(board.lastMove.to, 'e4');
console.log('✓ Test 2 Passed: Legal move (1. e4) executed and recorded.');

// -----------------------------------------------------------------------------
// Test 3: Illegal moves are strictly rejected
// -----------------------------------------------------------------------------
const fenBeforeIllegal = board.getFen();
// Try to move Black pawn backwards: e7 to e8 (illegal)
board._handleCgMove('e7', 'e8');
assert.strictEqual(board.getFen(), fenBeforeIllegal, 'Position must remain unchanged after illegal move');

// Try moving White pawn again when it is Black turn: e4 to e5
board._handleCgMove('e4', 'e5');
assert.strictEqual(board.getFen(), fenBeforeIllegal, 'Position must remain unchanged when moving out of turn');
console.log('✓ Test 3 Passed: Illegal moves rejected by authoritative chess.js rules engine.');

// -----------------------------------------------------------------------------
// Test 4: En Passant capture
// -----------------------------------------------------------------------------
const epBoard = new context.ChessBoardUI('chessBoard');
// 1. e4 Nf6 2. e5 d5 3. exd6 (en passant)
epBoard._handleCgMove('e2', 'e4');
epBoard._handleCgMove('g8', 'f6');
epBoard._handleCgMove('e4', 'e5');
epBoard._handleCgMove('d7', 'd5'); // creates en passant target on d6

const destsForE5 = epBoard._calcDests().get('e5') || [];
assert.ok(destsForE5.includes('d6'), 'd6 must be a legal en passant destination for White pawn on e5');

let epCaptured = null;
epBoard.onMove = (m) => { epCaptured = m; };
epBoard._handleCgMove('e5', 'd6');
assert.strictEqual(epCaptured.san, 'exd6');
assert.strictEqual(epBoard.chess.get('d5'), null, 'Black pawn on d5 must be removed by en passant');
console.log('✓ Test 4 Passed: En Passant capture executed correctly.');

// -----------------------------------------------------------------------------
// Test 5: Castling (Kingside and Queenside)
// -----------------------------------------------------------------------------
const castleBoard = new context.ChessBoardUI('chessBoard');
// 1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. O-O
castleBoard._handleCgMove('e2', 'e4');
castleBoard._handleCgMove('e7', 'e5');
castleBoard._handleCgMove('g1', 'f3');
castleBoard._handleCgMove('b8', 'c6');
castleBoard._handleCgMove('f1', 'c4');
castleBoard._handleCgMove('f8', 'c5');

const destsForE1 = castleBoard._calcDests().get('e1') || [];
assert.ok(destsForE1.includes('g1'), 'g1 must be a legal kingside castle destination for White King on e1');

let castleMove = null;
castleBoard.onMove = (m) => { castleMove = m; };
castleBoard._handleCgMove('e1', 'g1');
assert.strictEqual(castleMove.san, 'O-O');
assert.strictEqual(castleBoard.chess.get('g1').type, 'k');
assert.strictEqual(castleBoard.chess.get('f1').type, 'r', 'White rook must be placed on f1 after O-O');
console.log('✓ Test 5 Passed: Kingside castling executed with correct King and Rook placement.');

// -----------------------------------------------------------------------------
// Test 6: Pawn Promotion
// -----------------------------------------------------------------------------
const promoBoard = new context.ChessBoardUI('chessBoard', {
    fen: '8/4P3/8/8/8/8/8/4K2k w - - 0 1'
});
const promoDests = promoBoard._calcDests().get('e7') || [];
assert.ok(promoDests.includes('e8'), 'e8 must be a legal promotion destination');

let promoMove = null;
promoBoard.onMove = (m) => { promoMove = m; };
promoBoard._handleCgMove('e7', 'e8');
assert.strictEqual(promoMove.uci, 'e7e8q');
assert.strictEqual(promoBoard.chess.get('e8').type, 'q', 'Pawn must promote to Queen');
console.log('✓ Test 6 Passed: Pawn promotion to Queen executed correctly.');

// -----------------------------------------------------------------------------
// Test 7: Check Detection & Checkmate (Scholar's Mate)
// -----------------------------------------------------------------------------
const mateBoard = new context.ChessBoardUI('chessBoard');
// 1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7#
mateBoard._handleCgMove('e2', 'e4');
mateBoard._handleCgMove('e7', 'e5');
mateBoard._handleCgMove('d1', 'h5');
mateBoard._handleCgMove('b8', 'c6');
mateBoard._handleCgMove('f1', 'c4');
mateBoard._handleCgMove('g8', 'f6');
mateBoard._handleCgMove('h5', 'f7');

assert.strictEqual(mateBoard.chess.in_check(), true, 'Black King must be in check');
assert.strictEqual(mateBoard.chess.in_checkmate(), true, 'Black must be checkmated');
assert.strictEqual(mateBoard.isGameOver(), true, 'Game must be over');
assert.strictEqual(mateBoard._calcCheck(), 'black', 'Check must target black king');
assert.strictEqual(mateBoard._calcDests().size, 0, 'No legal moves must exist in checkmate');
console.log("✓ Test 7 Passed: Scholar's mate (checkmate) correctly detected and locks all moves.");

// -----------------------------------------------------------------------------
// Test 8: Stalemate Detection
// -----------------------------------------------------------------------------
const staleBoard = new context.ChessBoardUI('chessBoard', {
    fen: 'k7/8/1Q6/8/8/8/8/7K b - - 0 1'
});
assert.strictEqual(staleBoard.chess.in_stalemate(), true, 'Must detect stalemate');
assert.strictEqual(staleBoard.isGameOver(), true, 'Game must be over');
assert.strictEqual(staleBoard._calcDests().size, 0, 'No legal moves must exist in stalemate');
console.log('✓ Test 8 Passed: Stalemate correctly detected and verified.');

// -----------------------------------------------------------------------------
// Test 9: Navigation (Undo, Redo, GoToStart, GoToEnd, GoToPly)
// -----------------------------------------------------------------------------
const navBoard = new context.ChessBoardUI('chessBoard');
navBoard._handleCgMove('e2', 'e4');
navBoard._handleCgMove('e7', 'e5');
navBoard._handleCgMove('g1', 'f3');

assert.strictEqual(navBoard.historyIndex, 3);
navBoard.undo();
assert.strictEqual(navBoard.historyIndex, 2);
navBoard.undo();
assert.strictEqual(navBoard.historyIndex, 1);
navBoard.redo();
assert.strictEqual(navBoard.historyIndex, 2);
navBoard.goToStart();
assert.strictEqual(navBoard.historyIndex, 0);
navBoard.goToEnd();
assert.strictEqual(navBoard.historyIndex, 3);
navBoard.goToPly(1);
assert.strictEqual(navBoard.historyIndex, 1);
console.log('✓ Test 9 Passed: History navigation (undo/redo/start/end/ply) works accurately.');

// -----------------------------------------------------------------------------
// Test 10: Game Branching & Future Truncation
// -----------------------------------------------------------------------------
// From ply 1 (after 1. e4), play 1... c5 (Sicilian) instead of 1... e5
navBoard._handleCgMove('c7', 'c5');
assert.strictEqual(navBoard.historyIndex, 2);
assert.strictEqual(navBoard.history.length, 3, 'Old redo future must be truncated on branching');
assert.ok(navBoard.getPgn().includes('c5'), 'PGN must reflect new Sicilian branch');
console.log('✓ Test 10 Passed: Game branching truncates redo future and syncs accurately.');

// -----------------------------------------------------------------------------
// Test 11: Board Flipping & Theme Customization
// -----------------------------------------------------------------------------
const flipBoard = new context.ChessBoardUI('chessBoard');
assert.strictEqual(flipBoard.flipped, false);
flipBoard.flipBoard();
assert.strictEqual(flipBoard.flipped, true);
flipBoard.setTheme('classic-green', 'classic');
assert.strictEqual(flipBoard.boardTheme, 'classic-green');
assert.strictEqual(flipBoard.pieceTheme, 'classic');
console.log('✓ Test 11 Passed: Board flipping and theme switching work without side effects.');

// -----------------------------------------------------------------------------
// Test 12: Engine Arrows & Custom Highlights
// -----------------------------------------------------------------------------
const arrowBoard = new context.ChessBoardUI('chessBoard');
arrowBoard.setArrows([{ from: 'e2', to: 'e4', color: '#22c55e' }]);
assert.strictEqual(arrowBoard.arrows.length, 1);
assert.strictEqual(arrowBoard._buildAutoShapes()[0].brush, 'green');

arrowBoard.setCustomHighlights({ 'e4': 'blunder-square-played' });
assert.strictEqual(arrowBoard._buildCustomHighlightMap().get('e4'), 'blunder-square-played');

arrowBoard.clearArrows();
assert.strictEqual(arrowBoard.arrows.length, 0);

arrowBoard.clearCustomHighlights();
assert.strictEqual(arrowBoard._buildCustomHighlightMap().size, 0);
console.log('✓ Test 12 Passed: Engine arrows and custom highlights set and clear cleanly.');

console.log('\n======================================================');
console.log('ALL 12 CHESSGROUND INTERACTION & RULES TESTS PASSED!');
console.log('======================================================');
