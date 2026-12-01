/**
 * Eduardo, 2026-12-01: "un solo carrusel con botón de pausa", never "siete tarjetas apiladas".
 * With reduced motion the reviews (src/components/Testimonios) stay ONE carousel: no rotation and
 * no transition, one review on screen, moved by hand. So no stylesheet may turn the stage into a
 * stack, a row or a grid of every review, and the reduced-motion rules may only take the motion
 * away, never show the inactive cards.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const strip = (file) =>
  fs.readFileSync(path.resolve(__dirname, '../..', file), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');

const component = strip('src/components/Testimonios/styles.css');
const page = strip('src/styles/redesign.css');

/** The body of every `@media (prefers-reduced-motion: reduce)` block of a stylesheet. */
function reducedBlocks(css) {
  const found = [];
  let index = css.indexOf('@media (prefers-reduced-motion: reduce)');
  while (index !== -1) {
    const open = css.indexOf('{', index);
    let depth = 1;
    let cursor = open + 1;
    while (depth > 0) {
      if (css[cursor] === '{') depth += 1;
      if (css[cursor] === '}') depth -= 1;
      cursor += 1;
    }
    found.push(css.slice(open + 1, cursor - 1));
    index = css.indexOf('@media (prefers-reduced-motion: reduce)', cursor);
  }
  return found;
}

test('the reduced-motion rules of the reviews only remove motion', () => {
  const rules = reducedBlocks(page)
    .join('\n')
    .split('}')
    .filter((rule) => /\.resena\b|\.resenas__escenario/.test(rule));
  assert.ok(rules.length > 0, 'the reviews have a reduced-motion rule');
  for (const rule of rules) {
    assert.doesNotMatch(rule, /opacity:\s*1/, 'inactive reviews stay hidden');
    assert.doesNotMatch(rule, /grid-area:\s*auto/, 'the reviews do not leave the one grid cell');
    assert.doesNotMatch(rule, /pointer-events:\s*auto/, rule);
  }
});

test('at no width or preference do the reviews turn into a stack, a row or a grid of columns', () => {
  for (const css of [component, page]) {
    const stage = [...css.matchAll(/\.resenas__escenario\s*\{([^}]*)\}/g)].map((m) => m[1]).join('\n');
    assert.doesNotMatch(stage, /grid-template-columns/);
    assert.doesNotMatch(stage, /grid-auto-flow:\s*(row|column)/);
    assert.doesNotMatch(stage, /overflow-x:\s*(auto|scroll)/);
    assert.doesNotMatch(stage, /scroll-snap-type/);
  }
  assert.equal(reducedBlocks(component).length, 0, 'the component stylesheet has no reduced-motion layout');
});

test('the stage keeps every review in the same grid cell, so the section never jumps', () => {
  assert.match(page, /\.resenas__escenario\s*>\s*\*\s*\{\s*grid-area:\s*1\s*\/\s*1/);
});
