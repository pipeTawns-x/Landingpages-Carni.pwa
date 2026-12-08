/**
 * Round 4 (design finish review), the stylesheet side of what Django tests cannot see:
 * - the cover headline follows docs/design/loop-final.md 2.2 (Fraunces, 56 px up to 96 px,
 *   tracking -0.03em, left aligned) and enters word by word only when motion is allowed;
 * - the gradient over the film is 0 % at 40 % of the height, 55 % at 65 % and 80 % at the foot;
 * - the landing reveals (bento, cards, titles) start hidden only from 768 px up and with motion
 *   allowed, so at 390 the page is complete even if the visitor never scrolls;
 * - the catalogue header is in the display serif and cannot push the page wider than the screen.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '../..');
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8');
const motion = read('css/components/store-motion.css');
const products = read('css/components/products-page.css');
const script = read('src/landing/landing-motion.ts');

/** The declarations of every plain rule whose selector list includes `selector`, joined. */
const rule = (css, selector) => {
  const bodies = [];
  for (const [, selectors, body] of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    const list = selectors.replace(/\/\*[\s\S]*?\*\//g, '').split(',').map((part) => part.trim());
    if (list.includes(selector)) bodies.push(body);
  }
  return bodies.join(';');
};

test('the cover headline is Fraunces, clamp(56px, 7vw, 112px), tight and left aligned', () => {
  const title = rule(motion, '.home-hero-video__title');
  assert.match(title, /font-family:\s*'Fraunces Variable'/);
  assert.match(title, /font-size:\s*clamp\(56px,\s*7vw,\s*112px\)/);
  assert.match(title, /letter-spacing:\s*-0\.03em/);
  assert.match(title, /text-align:\s*left/);
});

test('the film fades to black as the loop asks: 0 % at 40 %, 55 % at 65 %, 80 % at the foot', () => {
  const overlay = rule(motion, '.django-landing .home-hero-video__overlay');
  assert.match(overlay, /linear-gradient\(/);
  assert.match(overlay, /rgba\(5,\s*5,\s*5,\s*0\)\s*40%/);
  assert.match(overlay, /rgba\(5,\s*5,\s*5,\s*0\.55\)\s*65%/);
  assert.match(overlay, /rgba\(5,\s*5,\s*5,\s*0\.8\)\s*100%/);
});

test('the headline words enter with a CSS animation only when motion is allowed', () => {
  const blocks = motion.match(/@media \(prefers-reduced-motion: no-preference\)\s*\{[\s\S]*?\n\}/g);
  const inside = blocks.join('\n');
  assert.match(inside, /\.hero-word\s*\{[^}]*animation:\s*hero-word/);
  const outside = blocks.reduce((css, block) => css.replace(block, ''), motion);
  assert.doesNotMatch(outside, /\.hero-word\s*\{[^}]*animation/);
  assert.match(motion, /@keyframes hero-word/);
});

test('the primary button is the only filled one and the quiet one is an outline', () => {
  assert.match(rule(motion, '.home-hero-video__cta'), /min-height:\s*(44|48|56)px/);
  assert.match(rule(motion, '.home-hero-video__cta'), /background:\s*var\(--carni-red/);
  assert.match(rule(motion, '.home-hero-video__cta--quiet'), /background:\s*transparent/);
});

test('the landing hides things to reveal them only from 768 px and with motion allowed', () => {
  assert.match(script, /\(prefers-reduced-motion: no-preference\) and \(min-width: 768px\)/);
  const desktop = script.slice(script.indexOf('(prefers-reduced-motion: no-preference) and (min-width: 768px)'));
  const phone = script.slice(0, script.indexOf('(prefers-reduced-motion: no-preference) and (min-width: 768px)'));
  for (const hidden of ['riseTitles(scope);', 'openBento(scope);', 'riseCards(scope);']) {
    assert.ok(desktop.includes(hidden), `${hidden} must run in the desktop context`);
    assert.ok(!phone.replace(/function [\s\S]*?\n}\n/g, '').includes(hidden), `${hidden} must not run on a phone`);
  }
});

test('the catalogue headline is in the display serif', () => {
  const h2 = rule(products, '.django-store .tw-catalog-shell__header h2');
  assert.match(h2, /font-family:\s*'Fraunces Variable'/);
  assert.match(h2, /font-weight:\s*(400|450|480|500)/);
});

test('the catalogue shell can shrink to a phone: min-width 0 and never wider than the screen', () => {
  for (const selector of ['.django-store .tw-catalog-shell', '.django-store .tw-catalog-shell__header', '.django-store .tw-filter-carril']) {
    const body = rule(products, selector);
    assert.match(body, /min-width:\s*0/, selector);
    assert.match(body, /max-width:\s*100%/, selector);
  }
  assert.match(rule(products, '.django-store ul.product-list'), /grid-template-columns:\s*repeat\(auto-fill,\s*minmax\(min\(100%,\s*17rem\),\s*1fr\)\)/);
  assert.match(rule(products, '.django-store .tw-card-shell__image'), /max-width:\s*100%/);
});

test('the card action is an outline, never a red fill (loop-final 2.3: 0 red fills in the grid)', () => {
  const action = rule(products, '.django-store .tw-card-shell__enlace');
  assert.match(action, /background:\s*transparent/);
  assert.match(action, /border:\s*1px solid/);
  assert.match(action, /min-height:\s*44px/);
  assert.doesNotMatch(action, /gradient|var\(--carni-red|#dc2626|#b91c1c/i);
});

test('the hit area of a Django catalog card stays still under the pointer', () => {
  const css = fs.readFileSync(path.resolve(__dirname, '../../css/components/products-page.css'), 'utf8');
  assert.match(css, /\.django-store \.producto-card:hover\s*\{[^}]*transform:\s*none/);
});
