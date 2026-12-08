/**
 * The product sheet in the Louis Vuitton layout (Eduardo L10, 2026-12-08; screenshots 55-60 of
 * la.louisvuitton.com; Engram #564, #565, #3688). Photos full-bleed down the left half on a calm
 * neutral surface; on the right, on ONE solid ivory surface (`--ficha-surface`), a narrow sticky
 * configurator in ink: quiet chips, a black pill, hairline rows. A slim bar with the same button
 * shows under the header once the panel is gone; four similar cuts per row edge to edge.
 * Static checks of the stylesheet and the template, plus the bar script in jsdom (node 26 strips
 * the types of src/products/ficha-lv.ts on import). The pixels are checked in Brave.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { JSDOM } = require('jsdom');

const root = path.resolve(__dirname, '../..');
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8');
const css = read('css/components/products-page.css').replace(/\/\*[\s\S]*?\*\//g, '');
const template = read('backend/ventas/templates/ventas/parciales/_ficha.html');

/** Every rule of the stylesheet as { query, selector, body }, media queries included. */
function rules(source) {
  const out = [];
  // Walks braces by depth, so a rule nested two or three levels deep (the motion block holds
  // @media and @starting-style inside it) keeps its media query.
  const walk = (text, query) => {
    let start = 0;
    while (start < text.length) {
      const open = text.indexOf('{', start);
      if (open === -1) return;
      let depth = 0;
      let close = open;
      for (; close < text.length; close += 1) {
        if (text[close] === '{') depth += 1;
        if (text[close] === '}' && (depth -= 1) === 0) break;
      }
      const head = text.slice(start, open).trim();
      const body = text.slice(open + 1, close);
      if (/^@(media|supports|container)/.test(head)) walk(body, `${query} ${head}`.trim());
      else out.push({ query, selector: head.replace(/\s+/g, ' '), body });
      start = close + 1;
    }
  };
  walk(source, '');
  return out;
}
const all = rules(css);
const forSheet = all.filter((r) => /\.ficha/.test(r.selector));
const decl = (body, prop) => (body.match(new RegExp(`(?:^|[;\\s{])${prop}\\s*:\\s*([^;]+)`)) || [])[1]?.trim();
const find = (selector, query = null) =>
  all.find((r) => r.selector === selector && (query === null ? r.query === '' : query.test(r.query)));
const desktop = /min-width:\s*900px/;

function luminance(hex) {
  const n = hex.replace('#', '');
  const full = n.length === 3 ? [...n].map((c) => c + c).join('') : n;
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(full.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const contrast = (a, b) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};
const scope = find('.django-store .ficha');
const token = (name) => decl(scope?.body || '', name);

test('the sheet reveals the boutique while controls keep their own surface', () => {
  assert.ok(scope, 'no `.django-store .ficha` rule');
  assert.equal((css.match(/--ficha-surface\s*:/g) || []).length, 1, '--ficha-surface is declared once');
  assert.match(token('--ficha-surface') || '', /^#[0-9a-f]{6}$/i);
  assert.equal(decl(scope.body, 'background'), 'transparent');
  assert.doesNotMatch(css, /:has\(\.ficha\)\s*\.boutique-scene/, 'the veil over the scene is gone: the surface covers it');
});

test('ink is near black and readable on the surface and on the photo surface', () => {
  for (const ground of ['--ficha-surface', '--ficha-foto-surface']) {
    for (const ink of ['--tinta', '--tenue']) {
      assert.ok(contrast(token(ink), token(ground)) >= 4.5, `${ink} on ${ground} under 4.5:1`);
    }
  }
  assert.ok(luminance(token('--tinta')) < 0.02, 'the ink is black, not grey');
  assert.ok(contrast(token('--control'), token('--ficha-surface')) >= 3, 'the edge of a chip is under 3:1');
});

test('no text-shadow, no blur and no plate behind the text of the panel', () => {
  for (const rule of forSheet) {
    const shadow = decl(rule.body, 'text-shadow');
    assert.ok(!shadow || shadow === 'none', `${rule.selector} draws a text-shadow`);
    assert.doesNotMatch(rule.body, /backdrop-filter\s*:\s*(?!none)/, `${rule.selector} blurs`);
  }
  for (const rule of forSheet.filter((r) => /\.ficha__(cuerpo|formulario|campos|resumen|acordeon|id)$/.test(r.selector))) {
    const bg = decl(rule.body, 'background') || decl(rule.body, 'background-color');
    assert.ok(!bg || /^(none|transparent)$/.test(bg), `${rule.selector} paints a plate: ${bg}`);
  }
});

// Eduardo, 2026-12-08 (after L11): «quítale ese fondo horrible blanco. Y vuelve al fondo beige»,
// «solamente en la parte de configuración del producto. En las imágenes se mantenga así como está».
// The beige he liked is the translucent gradient over the boutique (transparent behind the photos,
// beige behind the configurator); an opaque cream plate on the right half reads as white.
test('the configuration side shows the beige gradient over the boutique, with no cream plate on top', () => {
  for (const rule of all.filter((r) => /\.ficha__(columna|lienzo|foto|relacionados|similares)$/.test(r.selector))) {
    const bg = decl(rule.body, 'background') || decl(rule.body, 'background-color') || 'transparent';
    assert.match(bg, /^(none|transparent)$/, `${rule.selector} paints a plate over the beige gradient: ${bg}`);
  }
  const scene = read('css/components/boutique-scene.css');
  assert.match(
    scene,
    /:has\(\.ficha\) \.boutique-scene::after \{background:linear-gradient\(90deg,transparent,rgba\(255,238,213,\.68\) 55%,rgba\(255,238,213,\.73\)\)\}/,
    'the beige gradient behind the configurator is gone',
  );
});

test('the breadcrumb before the footer reads over the boutique: pills with light text', () => {
  const link = find('.django-store .ficha__migas a');
  assert.ok(link, 'no `.django-store .ficha__migas a` rule');
  assert.match(decl(link.body, 'background') || '', /^rgb\(23 17 13 \/ 0?\.\d+\)$/, 'the links need a dark pill');
  assert.match(decl(link.body, 'border-radius') || '', /^999px$/);
  assert.match(decl(link.body, 'color') || '', /^#fff8ee$/);
  const nav = find('.django-store .ficha__migas');
  assert.match(decl(nav.body, 'font-size') || '', /^0?\.9375rem$/, 'the trail is too small to read');
});

test('desktop: two equal halves, stronger than the 360 px column of search-sheet.css', () => {
  const grid = find('.django-store .ficha[data-ficha]', desktop);
  assert.ok(grid, 'search-sheet.css loads later with `.django-store .ficha`: the grid needs [data-ficha]');
  assert.match(decl(grid.body, 'grid-template-columns'), /^minmax\(0,\s*1fr\) minmax\(0,\s*1fr\)$/);
  assert.match(decl(grid.body, 'max-width') || '', /^none$/);
  assert.match(template, /<section class="ficha" data-ficha /);
});

test('the photos sit directly on the boutique, never stretched or rounded', () => {
  const photo = find('.django-store .ficha__foto');
  assert.ok(photo, 'no `.django-store .ficha__foto` rule');
  assert.match(decl(photo.body, 'object-fit'), /^contain$/);
  assert.match(decl(photo.body, 'border-radius'), /^0$/);
  assert.equal(decl(photo.body, 'background'), 'transparent');
  assert.equal(decl(find('.django-store .ficha__lienzo', desktop).body, 'background'), 'transparent');
  const tall = find('.django-store .ficha__foto', desktop);
  assert.ok(tall && /100dvh/.test(decl(tall.body, 'height')), 'a photo is about one viewport tall');
});

test('the configurator is a narrow sticky column, never a scroller of its own', () => {
  const body = find('.django-store .ficha__cuerpo');
  assert.ok(body && /360px/.test(decl(body.body, 'width') || ''), 'the panel content is at most 360 px');
  const sticky = find('.django-store .ficha__cuerpo', desktop);
  assert.match(decl(sticky.body, 'position'), /^sticky$/);
  assert.match(decl(sticky.body, 'top'), /^var\(--ficha-pegado,/);
  assert.doesNotMatch(sticky.body, /overflow-y\s*:\s*auto/);
});

test('chips are quiet: a thin edge, the chosen one an ink ring, no dark box', () => {
  const chip = find('.django-store .ficha__modo');
  assert.match(decl(chip.body, 'border'), /var\(--control\)/);
  assert.match(decl(chip.body, 'border-radius'), /^999px$/);
  assert.match(decl(chip.body, 'min-height'), /^44px$/);
  const chosen = find('.django-store .ficha__modo:has(input:checked)');
  assert.match(decl(chosen.body, 'background'), /^transparent$/);
  assert.match(decl(chosen.body, 'border-color'), /^var\(--tinta\)$/);
});

test('ONE black pill, full width; red stays for «Pagar»', () => {
  const button = find('.django-store .ficha .ficha__boton');
  assert.ok(button, 'no `.django-store .ficha .ficha__boton` rule');
  assert.match(decl(button.body, 'background'), /^var\(--tinta\)$/);
  assert.match(decl(button.body, 'color'), /^var\(--ficha-surface\)$/);
  assert.match(decl(button.body, 'border-radius'), /^999px$/);
  assert.match(decl(button.body, 'width'), /^100%$/);
  assert.match(decl(button.body, 'min-height'), /^(4[4-9]|5\d)px$/);
});

test('similar cuts: the catalogue grid on a phone, four catalogue cards per desktop row, no surface', () => {
  const base = find('.django-store .ficha__similares');
  assert.equal(decl(base.body, 'grid-template-columns'), decl(find('ul.product-list').body, 'grid-template-columns'), 'a phone follows the catalogue grid');
  assert.ok(decl(base.body, 'gap'));
  for (const sel of ['.django-store .ficha__similares', '.django-store .ficha__relacionados']) {
    const bg = decl(find(sel).body, 'background') || 'transparent';
    assert.match(bg, /^(none|transparent)$/, `${sel} paints a surface`);
  }
  const wide = find('.django-store .ficha__similares', desktop);
  assert.match(decl(wide.body, 'grid-template-columns'), /^repeat\(4,\s*minmax\(0,\s*1fr\)\)$/);
  assert.ok(template.includes('include "ventas/parciales/_tarjeta_producto.html"'));
});

test('the sticky bar sits under the header and stays out of sight until it is called', () => {
  const bar = find('.django-store .ficha__barra');
  assert.match(decl(bar.body, 'position'), /^fixed$/);
  assert.match(decl(bar.body, 'top'), /var\(--header-height/);
  // Hidden = transparent, click-through and inert (the attribute comes from the server).
  assert.match(decl(bar.body, 'opacity'), /^0$/);
  assert.match(decl(bar.body, 'pointer-events'), /^none$/);
  assert.equal(decl(bar.body, 'transform'), undefined, 'reduced motion gets no offset');
  const shown = find('.django-store .ficha__barra[data-visible]');
  assert.match(decl(shown.body, 'opacity'), /^1$/);
  assert.match(decl(shown.body, 'pointer-events'), /^auto$/);
  assert.match(template, /<div class="ficha__barra" data-ficha-barra inert/);
});

// The file's own rule (tests/visual/products-page.test.cjs): every transition lives in the
// `prefers-reduced-motion: no-preference` block, so reduced motion never gets one to cancel.
test('motion is transform and opacity only, and only for someone who accepts motion', () => {
  for (const rule of forSheet) {
    const t = decl(rule.body, 'transition');
    if (t === undefined) continue;
    assert.match(rule.query, /prefers-reduced-motion:\s*no-preference/, `${rule.selector} moves for reduced motion too`);
    for (const property of t.split(/,(?![^(]*\))/).map((part) => part.trim().split(/\s+/)[0])) {
      assert.ok(['transform', 'opacity'].includes(property), `${rule.selector} animates ${property}`);
    }
  }
  const slide = all.find((r) => r.selector === '.django-store .ficha__barra' && /no-preference/.test(r.query));
  assert.ok(slide, 'the bar slides only inside the motion block');
  assert.match(decl(slide.body, 'transform'), /translateY/);
  // The accordion sign swaps (+ to −) instead of turning, so there is nothing to animate.
  const opened = find('.django-store .ficha__acordeon[open] > .ficha__acordeon-fila::after');
  assert.match(decl(opened.body, 'transform'), /^none$/);
});

test('a phone gets no sideways scroll and the photos swipe before the order form', () => {
  assert.match(decl(scope.body, 'overflow-x'), /^clip$/);
  const modes = find('.django-store .ficha__modos');
  assert.match(decl(modes.body, 'flex-wrap'), /^wrap$/);
  const gallery = all.find((r) => r.selector === '.django-store .ficha__lienzo' && /max-width/.test(r.query) && /scroll-snap-type/.test(r.body));
  assert.ok(gallery && /grid-auto-flow:\s*column/.test(gallery.body));
  assert.match(gallery.body, /overflow-x:\s*auto/);
});

test('the template keeps the quote hooks, numbers the photos and brings no inline style', () => {
  for (const hook of ['data-configurador', 'data-cotizar', 'data-resumen', 'data-cantidad', 'name="currency"', 'name="mode"', 'data-aviso-stock']) {
    assert.ok(template.includes(hook), `the template lost ${hook}`);
  }
  assert.match(template, /foto \{\{ forloop\.counter \}\} de \{\{ distinct_photo_count \}\}/);
  assert.doesNotMatch(template, /\sstyle="/);
});

test('the sticky top lets a tall panel stop with its foot on screen', async () => {
  const { stickyTop } = await import(pathToFileURL(path.join(root, 'src/products/ficha-lv.ts')).href);
  assert.equal(stickyTop(72, 900, 600), 104, 'a short panel sticks under the header');
  assert.equal(stickyTop(72, 900, 1100), -232, 'a tall panel sticks once its foot reaches the bottom');
});

test('the bar shows only once the main button has left above the viewport', async () => {
  const dom = new JSDOM(`<!doctype html><body>
    <header class="main-header"></header>
    <section class="ficha" data-ficha><div class="ficha__cuerpo"><button class="ficha__boton">Agregar a la bolsa</button></div>
    <div class="ficha__barra" data-ficha-barra inert><button class="ficha__barra-boton">Agregar a la bolsa</button></div></section></body>`);
  let observed;
  class FakeObserver {
    constructor(callback) { observed = { callback, targets: [] }; }
    observe(target) { observed.targets.push(target); }
    disconnect() {}
  }
  for (const [name, value] of Object.entries({ window: dom.window, document: dom.window.document, HTMLElement: dom.window.HTMLElement, IntersectionObserver: FakeObserver })) {
    Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
  }
  const { wireFichaLv } = await import(`${pathToFileURL(path.join(root, 'src/products/ficha-lv.ts')).href}?t=${Math.random()}`);
  wireFichaLv(dom.window.document);
  const doc = dom.window.document;
  const bar = doc.querySelector('[data-ficha-barra]');
  assert.equal(observed.targets[0], doc.querySelector('.ficha__boton'), 'it watches the main button');
  const report = (isIntersecting, top) => observed.callback([{ isIntersecting, boundingClientRect: { top, bottom: top + 50 } }]);

  report(false, 1200);
  assert.ok(!bar.hasAttribute('data-visible') && bar.hasAttribute('inert'), 'below the fold: not yet');
  report(false, -300);
  assert.ok(bar.hasAttribute('data-visible') && !bar.hasAttribute('inert'), 'gone above: the bar shows and takes focus');
  report(true, 200);
  assert.ok(!bar.hasAttribute('data-visible') && bar.hasAttribute('inert'), 'back in view: the bar hides');
  dom.window.close();
});
