const fs = require('fs');
const path = require('path');

const srcPath = path.join(__dirname, '..', 'node_modules', 'chessground', 'dist', 'chessground.min.js');
let code = fs.readFileSync(srcPath, 'utf8');

// Replace ES module export with universal browser / node assignment
code = code.replace('export{Nr as Chessground,Et as initModule};', '');

const wrapped = `(function(global) {
${code}
global.Chessground = Nr;
if (typeof window !== 'undefined') {
    window.Chessground = Nr;
}
if (typeof module !== 'undefined' && module.exports) {
    module.exports = { Chessground: Nr, initModule: Et };
}
})(typeof window !== 'undefined' ? window : (typeof global !== 'undefined' ? global : this));
`;

const destPath = path.join(__dirname, '..', 'app', 'static', 'vendor', 'chessground.min.js');
fs.writeFileSync(destPath, wrapped, 'utf8');
console.log('Successfully generated app/static/vendor/chessground.min.js (' + wrapped.length + ' bytes)');
