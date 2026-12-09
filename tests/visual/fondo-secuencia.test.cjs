/**
 * Boutique background, catalogue side (unit G of odd/tasks/cierre-version-diciembre.md, L9):
 * - no plate behind the catalogue heading or the breadcrumb, no subtitle shadows;
 * - the wall sign of frame 1 cannot read through the gaps between cards: the product pages get
 *   the same continuous exposure as the landing, over the photograph;
 * - no empty band above «Elige tu corte»;
 * - ONE scroll mechanism (the canvas of scene.js): no second CSS timeline, no old hearth;
 * - reduced motion keeps the still frame, and nothing here animates layout.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '../..');
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8');
const scene = read('css/components/boutique-scene.css');
const script = read('src/boutique/scene.js');

/** Declarations of every rule whose selector list contains `selector` (comments stripped). */
const rule = (css, selector) => {
  const bodies = [];
  for (const [, selectors, body] of css.replace(/\/\*[\s\S]*?\*\//g, '').matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    if (selectors.split(',').map((s) => s.trim()).includes(selector)) bodies.push(body);
  }
  return bodies.join(';');
};
const alpha = (decl) => {
  const m = /rgba\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*([\d.]+)\s*\)/g;
  return [...decl.matchAll(m)].map((x) => Number(x[1]));
};

test('the catalogue heading has no plate behind it', () => {
  const header = rule(scene, 'body[data-boutique] .tw-catalog-shell__header');
  assert.match(header, /background:\s*none|background:\s*transparent/);
  assert.match(header, /box-shadow:\s*none/);
  assert.match(header, /border:\s*(0|none)/);
});

test('the breadcrumb has no dark plate and no shadow', () => {
  const crumb = rule(scene, 'body[data-boutique] .breadcrumb');
  assert.doesNotMatch(crumb, /background:\s*#271d17|background:\s*#[0-9a-f]{6,8}\b/i);
  assert.doesNotMatch(crumb, /text-shadow:\s*(?!none)/);
});

test('no subtitle-style shadows anywhere in the scene', () => {
  assert.doesNotMatch(scene.replace(/text-shadow:\s*none/g, ''), /text-shadow/);
});

test('product pages carry a continuous exposure strong enough to hide the wall sign in the gaps', () => {
  const veil = rule(scene, '.django-store[data-boutique] .boutique-scene::after');
  assert.match(veil, /linear-gradient|background/);
  const stops = alpha(veil);
  assert.ok(stops.length >= 2, 'a gradient with alpha stops');
  assert.ok(Math.min(...stops) >= 0.55, `lowest alpha ${Math.min(...stops)} must be >= 0.55`);
});

test('the wall sign is softened where it sits, with a feathered blur patch, not a plate', () => {
  const patch = rule(scene, '.django-store[data-boutique] .boutique-scene::before');
  assert.match(patch, /backdrop-filter:\s*blur\(/);
  assert.match(patch, /mask-image:\s*radial-gradient/);
  assert.doesNotMatch(patch, /background(-color)?:\s*(#|rgb)/);
});

test('no empty band above «Elige tu corte»', () => {
  const zone = rule(scene, 'body[data-boutique] .products-main-layout>.products-top-zone');
  assert.doesNotMatch(zone, /9vh/);
  const pad = /padding-top:\s*clamp\(\s*([\d.]+)rem\s*,\s*([\d.]+)vh\s*,\s*([\d.]+)rem\s*\)/.exec(zone);
  assert.ok(pad, 'padding-top is a clamp');
  assert.ok(Number(pad[3]) <= 1.5, 'upper bound at most 1.5rem');
  assert.match(rule(scene, 'body[data-boutique] .tw-catalog-shell'), /margin-top:\s*0/);
});

test('one scroll mechanism: the canvas of scene.js, not a CSS timeline, not the old hearth', () => {
  assert.doesNotMatch(scene, /animation-timeline|scroll-timeline|view-timeline/);
  for (const t of ['index', 'productos', 'acceso']) {
    assert.doesNotMatch(read(`backend/ventas/templates/ventas/${t}.html`), /data-store-hearth/);
  }
  for (const e of ['home', 'products', 'auth']) {
    const entry = read(`src/entry/${e}.tsx`);
    assert.equal((entry.match(/boutique\/scene\.js/g) || []).length, 1, e);
  }
});

test('the frame sequence respects reduced motion and never shifts layout', () => {
  assert.match(scene, /@media\(prefers-reduced-motion:reduce\)\{\.boutique-scene canvas\{display:none\}\}/);
  assert.match(script, /prefers-reduced-motion: reduce/);
  assert.match(script, /motion\.matches/);
  const sceneBox = rule(scene, '.boutique-scene');
  assert.match(sceneBox, /position:\s*fixed/);
  assert.match(sceneBox, /pointer-events:\s*none/);
});
