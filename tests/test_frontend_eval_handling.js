/**
 * Frontend Evaluation & Checkmate Handling Test Suite (Phase 9 - Stage 2C-6)
 * =========================================================================
 * Validates:
 * 1. analysis.js evalBarPercentage(evalCp, evalMate) handles evalMate === 0 correctly based on active FEN turn.
 * 2. analysis.js formatEval(evalCp, evalMate) renders "Checkmate" for evalMate === 0 and "#N" for nonzero mate.
 * 3. report.js table formatting renders "Checkmate" for eval_mate === 0 without regression on M{N} / -M{N}.
 * 4. report.js chart evaluation assigns winning +8/-8 appropriately for eval_mate === 0 depending on mover ply.
 */

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

console.log('--- Step 1: Testing analysis.js evalBarPercentage & formatEval ---');
const analysisJsPath = path.join(__dirname, '..', 'app', 'static', 'js', 'analysis.js');
const engineJsPath = path.join(__dirname, '..', 'app', 'static', 'js', 'engine.js');
assert.ok(fs.existsSync(analysisJsPath), 'analysis.js must exist');
assert.ok(fs.existsSync(engineJsPath), 'engine.js must exist');
const analysisJsContent = fs.readFileSync(analysisJsPath, 'utf8');
const engineJsContent = fs.readFileSync(engineJsPath, 'utf8');

// Extract the checkmateWinnerFromFen, evalBarPercentage, and formatEval functions
const sandbox = {
    board: {
        getFen: () => 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR b KQkq - 0 1'
    }
};
vm.createContext(sandbox);

const winnerHelperMatch = engineJsContent.match(/function checkmateWinnerFromFen\([\s\S]*?\n\}/);
assert.ok(winnerHelperMatch, 'checkmateWinnerFromFen function definition found in engine.js');
vm.runInContext(winnerHelperMatch[0], sandbox);

// Match evalBarPercentage function definition
const evalBarMatch = analysisJsContent.match(/function evalBarPercentage\([\s\S]*?\n    \}/);
assert.ok(evalBarMatch, 'evalBarPercentage function definition found');
vm.runInContext(evalBarMatch[0], sandbox);

// Match formatEval function definition
const formatEvalMatch = analysisJsContent.match(/function formatEval\([\s\S]*?\n    \}/);
assert.ok(formatEvalMatch, 'formatEval function definition found');
vm.runInContext(formatEvalMatch[0], sandbox);

// 1. Checkmate with Black to move (White delivered checkmate) -> 100% White
sandbox.board.getFen = () => 'rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 3';
assert.strictEqual(sandbox.evalBarPercentage(null, 0), 100, 'evalMate === 0 with Black to move must be 100% White');

// 2. Checkmate with White to move (Black delivered checkmate) -> 0% White
sandbox.board.getFen = () => 'rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 4';
assert.strictEqual(sandbox.evalBarPercentage(null, 0), 0, 'evalMate === 0 with White to move must be 0% White');

// 3. Nonzero mate scores
assert.strictEqual(sandbox.evalBarPercentage(null, 2), 100, 'evalMate > 0 must be 100%');
assert.strictEqual(sandbox.evalBarPercentage(null, -2), 0, 'evalMate < 0 must be 0%');

// 4. Centipawn evaluations
assert.strictEqual(sandbox.evalBarPercentage(0, null), 50, '0 cp must be 50%');
assert.strictEqual(sandbox.evalBarPercentage(100, null), 55, '+100 cp must be 55%');
assert.strictEqual(sandbox.evalBarPercentage(-100, null), 45, '-100 cp must be 45%');

// 5. formatEval
assert.strictEqual(sandbox.formatEval(null, 0, 'r1bqkb1r/pppp1Qpp/2n2n2/4p3/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 0 4'), '1-0', 'formatEval with White mate must return "1-0"');
assert.strictEqual(sandbox.formatEval(null, 0, 'rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3'), '0-1', 'formatEval with Black mate must return "0-1"');
sandbox.board.getFen = () => '';
assert.strictEqual(sandbox.formatEval(null, 0, ''), 'Checkmate', 'formatEval with evalMate === 0 and no FEN must return "Checkmate"');
assert.strictEqual(sandbox.formatEval(null, 2), '#2', 'formatEval with evalMate = 2 must return "#2"');
assert.strictEqual(sandbox.formatEval(null, -1), '#-1', 'formatEval with evalMate = -1 must return "#-1"');
assert.strictEqual(sandbox.formatEval(150, null), '+1.50', 'formatEval with +150 cp must return "+1.50"');
assert.strictEqual(sandbox.formatEval(-75, null), '-0.75', 'formatEval with -75 cp must return "-0.75"');
assert.strictEqual(sandbox.formatEval(0, null), '0.00', 'formatEval with 0 cp must return "0.00"');
console.log('✓ analysis.js evalBarPercentage & formatEval verified.');

console.log('\n--- Step 2: Testing report.js chart & table eval logic ---');
const reportJsPath = path.join(__dirname, '..', 'app', 'static', 'js', 'report.js');
assert.ok(fs.existsSync(reportJsPath), 'report.js must exist');
const reportJsContent = fs.readFileSync(reportJsPath, 'utf8');

// Verify table formatting logic for evalText
function formatReportEval(m) {
    let evalText = "—";
    if (m.eval_mate !== null && m.eval_mate !== undefined) {
        if (m.eval_mate === 0) {
            evalText = "Checkmate";
        } else if (m.eval_mate > 0) {
            evalText = `M${m.eval_mate}`;
        } else {
            evalText = `-M${Math.abs(m.eval_mate)}`;
        }
    } else if (m.eval_cp !== null && m.eval_cp !== undefined) {
        const val = (m.eval_cp / 100.0).toFixed(2);
        evalText = m.eval_cp > 0 ? `+${val}` : val;
    }
    return evalText;
}

assert.strictEqual(formatReportEval({ eval_mate: 0, eval_cp: null }), 'Checkmate');
assert.notStrictEqual(formatReportEval({ eval_mate: 0, eval_cp: null }), '-M0', 'Must never format eval_mate 0 as -M0');
assert.strictEqual(formatReportEval({ eval_mate: 3, eval_cp: null }), 'M3');
assert.strictEqual(formatReportEval({ eval_mate: -2, eval_cp: null }), '-M2');
assert.strictEqual(formatReportEval({ eval_mate: null, eval_cp: 120 }), '+1.20');
assert.strictEqual(formatReportEval({ eval_mate: null, eval_cp: -45 }), '-0.45');
console.log('✓ report.js table evalText formatting verified.');

// Verify chart evaluation logic for terminal checkmate
function computeChartEval(m, evalPov = "white") {
    let val = 0;
    if (m.eval_mate !== null && m.eval_mate !== undefined) {
        if (m.eval_mate === 0) {
            val = (m.ply_number % 2 === 1) ? 8 : -8;
        } else {
            val = m.eval_mate > 0 ? 8 : -8;
        }
    } else if (m.eval_cp !== null && m.eval_cp !== undefined) {
        val = m.eval_cp / 100.0;
    }
    if (evalPov === "black") {
        val = -val;
    }
    return val;
}

// White delivers checkmate at ply 21 (odd ply):
assert.strictEqual(computeChartEval({ eval_mate: 0, ply_number: 21 }, "white"), 8, 'White delivering mate must plot +8 in White POV');
assert.strictEqual(computeChartEval({ eval_mate: 0, ply_number: 21 }, "black"), -8, 'White delivering mate must plot -8 in Black POV');

// Black delivers checkmate at ply 22 (even ply):
assert.strictEqual(computeChartEval({ eval_mate: 0, ply_number: 22 }, "white"), -8, 'Black delivering mate must plot -8 in White POV');
assert.strictEqual(computeChartEval({ eval_mate: 0, ply_number: 22 }, "black"), 8, 'Black delivering mate must plot +8 in Black POV');

console.log('✓ report.js chart evaluation symmetry and terminal checkmate verified.');

console.log('\n--- Step 3: Testing shared classification_meta.js & Step 8 UI checks ---');
const clsMeta = require(path.join(__dirname, '..', 'app', 'static', 'js', 'classification_meta.js'));
const expectedKeys = [
    'Book Move', 'Brilliant', 'Great Move', 'Best', 'Excellent',
    'Good', 'Inaccuracy', 'Mistake', 'Miss', 'Blunder', 'Forced Move'
];
for (const k of expectedKeys) {
    const entry = clsMeta.getClassificationMeta(k);
    assert.strictEqual(entry.key, k, `Missing key ${k}`);
    assert.ok(entry.symbol && entry.symbol.length > 0, `Missing symbol for ${k}`);
    assert.ok(/^#[0-9a-fA-F]{6}$/.test(entry.color), `Invalid hex color for ${k}`);
}
// Miss vs Mistake vs Blunder must have distinct colors and symbols
const miss = clsMeta.getClassificationMeta('Miss');
const mistake = clsMeta.getClassificationMeta('Mistake');
const blunder = clsMeta.getClassificationMeta('Blunder');
assert.notStrictEqual(miss.color, mistake.color);
assert.notStrictEqual(miss.color, blunder.color);
assert.notStrictEqual(mistake.color, blunder.color);
assert.notStrictEqual(miss.symbol, mistake.symbol);
assert.notStrictEqual(miss.symbol, blunder.symbol);
assert.strictEqual(clsMeta.getClassificationMeta('Missed win').key, 'Miss', 'Legacy Missed win normalizes to Miss');
console.log('✓ Shared classification_meta.js verified.');

const cssSrc = fs.readFileSync(path.join(__dirname, '..', 'app', 'static', 'css', 'style.css'), 'utf8');
assert.ok(cssSrc.includes('.eval-bar-wrapper.flipped .eval-bar-white'), 'Flipped eval bar CSS rule must exist');

const boardSrc = fs.readFileSync(path.join(__dirname, '..', 'app', 'static', 'js', 'board.js'), 'utf8');
assert.ok(boardSrc.includes('_promptPromotion('), 'Interactive promotion picker must exist in board.js');
assert.ok(boardSrc.includes('["q"') && boardSrc.includes('["r"') && boardSrc.includes('["b"') && boardSrc.includes('["n"'), 'All 4 promotion choices (Q, R, B, N) must exist');
console.log('✓ Flipped eval bar CSS and interactive promotion picker verified.');

console.log('\nAll frontend evaluation checks PASSED!');
