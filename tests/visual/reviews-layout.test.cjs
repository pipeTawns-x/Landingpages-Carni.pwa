const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const css = fs.readFileSync(path.join(__dirname, '../../src/components/Testimonios/styles.css'), 'utf8');

test('two equally wide groups form each seamless ribbon', () => {
  assert.match(css, /review-wall-loop\s*\{\s*to\s*\{\s*transform:\s*translateX\(-50%\)/);
  assert.match(css, /data-review-lane="2"[^}]+animation-direction:\s*reverse/);
});
test('the animation requires full motion; offscreen tracks pause', () => {
  assert.match(css, /@media\s*\(prefers-reduced-motion:\s*no-preference\)\s*\{\s*\.review-wall\[data-moving="?true"?\] \.review-wall__track\s*\{\s*animation:/);
  assert.match(css, /data-visible="?false"?[^}]+animation-play-state:\s*paused/);
});
test('resting rows are manually scrollable and viewport-bounded on narrow devices', () => {
  assert.match(css, /data-moving="?false"?[^}]+overflow-x:\s*auto/);
  assert.match(css, /review-wall__track li[^}]+max-width:\s*83vw/);
});
