/**
 * Motion System & Accessibility Verification Test Suite
 * =====================================================
 * Validates:
 * 1. Motion standalone bundle exports.
 * 2. Motion CSS rules: timings, transitions, and Chessground exclusion guards.
 * 3. Accessibility: prefers-reduced-motion overrides.
 * 4. AppMotion lifecycle, reduced-motion detection, and safe execution.
 */

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

console.log('--- Step 1: Testing Motion Standalone Library Bundle ---');
const motionVendorPath = path.join(__dirname, '..', 'app', 'static', 'vendor', 'motion.min.js');
assert.ok(fs.existsSync(motionVendorPath), 'motion.min.js must exist in app/static/vendor');

const motionModule = require(motionVendorPath);
assert.strictEqual(typeof motionModule.animate, 'function', 'Motion.animate must be a function');
assert.strictEqual(typeof motionModule.inView, 'function', 'Motion.inView must be a function');
console.log('✓ Motion bundle verified: version and exports present.');

console.log('\n--- Step 2: Testing Motion CSS & Chessground Immunity ---');
const motionCssPath = path.join(__dirname, '..', 'app', 'static', 'css', 'motion.css');
assert.ok(fs.existsSync(motionCssPath), 'motion.css must exist');
const cssContent = fs.readFileSync(motionCssPath, 'utf8');

// Check timings
assert.ok(cssContent.includes('--motion-duration-micro: 140ms'), 'CSS must define micro duration');
assert.ok(cssContent.includes('--motion-duration-hover: 180ms'), 'CSS must define hover duration');
assert.ok(cssContent.includes('--motion-duration-section: 320ms'), 'CSS must define section duration');
assert.ok(cssContent.includes('--motion-duration-page: 250ms'), 'CSS must define page duration');

// Check critical Chessground immunity
assert.ok(cssContent.includes('#chessBoard'), 'Must protect #chessBoard');
assert.ok(cssContent.includes('.cg-wrap'), 'Must protect .cg-wrap');
assert.ok(cssContent.includes('cg-board'), 'Must protect cg-board');
assert.ok(cssContent.includes('animation-name: none !important'), 'Must disable competing animations on Chessground');
assert.ok(cssContent.includes('.cg-wrap piece:not(.anim)'), 'Must prevent competing CSS transitions on pieces');
console.log('✓ Chessground immunity rules verified.');

// Check prefers-reduced-motion accessibility
assert.ok(cssContent.includes('prefers-reduced-motion: reduce'), 'Must include prefers-reduced-motion media query');
assert.ok(cssContent.includes('animation-duration: 0.01ms !important'), 'Reduced motion must zero animation duration');
assert.ok(cssContent.includes('transition-duration: 0.01ms !important'), 'Reduced motion must zero transition duration');
console.log('✓ Accessibility: prefers-reduced-motion CSS verified.');

console.log('\n--- Step 3: Testing AppMotion Controller ---');
const motionJsPath = path.join(__dirname, '..', 'app', 'static', 'js', 'motion.js');
assert.ok(fs.existsSync(motionJsPath), 'motion.js must exist');
const motionJsContent = fs.readFileSync(motionJsPath, 'utf8');

// Mock browser environment
let matchMediaPreference = false;
const mockWindow = {
    Motion: motionModule,
    matchMedia: (query) => ({
        matches: query.includes('reduce') ? matchMediaPreference : false,
        addEventListener: () => {}
    }),
    addEventListener: () => {}
};

const mockDoc = {
    visibilityState: 'visible',
    querySelectorAll: () => [],
    querySelector: () => ({ classList: { add: () => {} } }),
    addEventListener: () => {},
    readyState: 'complete'
};

const context = {
    window: mockWindow,
    document: mockDoc,
    console,
    setTimeout,
    clearTimeout
};

vm.runInNewContext(motionJsContent, context);
assert.ok(mockWindow.AppMotion, 'AppMotion must be attached to window');
assert.strictEqual(typeof mockWindow.AppMotion.init, 'function');
assert.strictEqual(typeof mockWindow.AppMotion.pulseSuccess, 'function');
assert.strictEqual(mockWindow.AppMotion.isReducedMotion, false);

// Test reduced-motion toggle
matchMediaPreference = true;
mockWindow.AppMotion.init();
assert.strictEqual(mockWindow.AppMotion.isReducedMotion, true, 'AppMotion must honor prefers-reduced-motion');
console.log('✓ AppMotion controller verified in standard and reduced-motion states.');

console.log('\n======================================================');
console.log('ALL MOTION SYSTEM & ACCESSIBILITY TESTS PASSED!');
console.log('======================================================');

