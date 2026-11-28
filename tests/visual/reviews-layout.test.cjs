/**
 * Eduardo: "las 7 reseñas van en carrusel, no apiladas". Without motion the reviews carousel
 * (src/components/Testimonios) stops rotating and shows every review; its own stylesheet keeps
 * it a carousel: one horizontal row that snaps card by card at every width, never a stack and
 * never a grid of columns. The row is reachable by keyboard and moved by the arrows (Jest).
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const css = fs
  .readFileSync(path.resolve(__dirname, '../../src/components/Testimonios/styles.css'), 'utf8')
  .replace(/\/\*[\s\S]*?\*\//g, '');

/** The body of every `@media` block, with its condition. */
function blocks() {
  const found = [];
  let index = css.indexOf('@media');
  while (index !== -1) {
    const open = css.indexOf('{', index);
    const head = css.slice(index, open).trim();
    let depth = 1;
    let cursor = open + 1;
    while (depth > 0) {
      if (css[cursor] === '{') depth += 1;
      if (css[cursor] === '}') depth -= 1;
      cursor += 1;
    }
    found.push({ head, body: css.slice(open + 1, cursor - 1) });
    index = css.indexOf('@media', cursor);
  }
  return found;
}

const rule = (block, selector) => {
  const match = block.match(new RegExp(`(^|[}\\s])${selector.replace(/[.[\]]/g, '\\$&')}\\s*\\{([^}]*)\\}`));
  return match ? match[2] : '';
};

test('without motion the reviews are one row that snaps card by card', () => {
  const still = blocks().find(({ head }) => head === '@media (prefers-reduced-motion: reduce)');
  assert.ok(still, 'the component stylesheet has no reduced-motion block');
  const row = rule(still.body, '.resenas__escenario');
  assert.match(row, /grid-auto-flow:\s*column/);
  assert.match(row, /overflow-x:\s*auto/);
  assert.match(row, /scroll-snap-type:\s*x mandatory/);
  assert.match(rule(still.body, '.resena'), /scroll-snap-align:\s*start/);
});

test('at no width do the reviews turn into a grid of columns or stop scrolling sideways', () => {
  for (const { head, body } of blocks()) {
    const row = rule(body, '.resenas__escenario');
    assert.doesNotMatch(row, /grid-template-columns/, head);
    assert.doesNotMatch(row, /grid-auto-flow:\s*row/, head);
    assert.doesNotMatch(row, /overflow-x:\s*visible/, head);
  }
});
