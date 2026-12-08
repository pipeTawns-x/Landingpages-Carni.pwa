/* Unit L: the drawer as a ticket. Static checks over the template, the script and bolsa.css. */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const read = (file) => fs.readFileSync(path.resolve(__dirname, '../..', file), 'utf8');
const html = read('backend/ventas/templates/ventas/parciales/_bolsa.html');
const css = read('css/components/bolsa.css');
const script = read('src/products/bolsa.ts');

test('the drawer asks the server for the cart and its main action is Pagar', () => {
  assert.match(html, /data-url-bolsa="\{% url 'ventas:carrito' %}"/);
  assert.match(html, /<a class="bolsa__principal" href="\{% url 'ventas:carrito_resumen' %}">Pagar<\/a>/);
  assert.match(html, /data-bolsa-total/);
  assert.doesNotMatch(html, /\$\s*\{\{|floatformat/, 'the page prints no price: the server quotes it');
});

test('the drawer announces changes and keeps an empty state', () => {
  assert.match(html, /role="status" aria-live="polite" data-bolsa-estado/);
  assert.match(html, /data-bolsa-vacio/);
  assert.match(html, /Tu carrito está vacío\./);
});

test('the script never computes a price: it only formats the text the server sent', () => {
  assert.doesNotMatch(script, /precio\s*[*+]|total\s*[*+]|Number\(linea\.precio\)\s*[*+]|reduce\(/);
  assert.match(script, /Accept: 'application\/json'/);
  assert.match(script, /X-CSRFToken/);
  assert.doesNotMatch(script, /innerHTML/, 'data from the server is written with textContent only');
});

test('bolsa.css: 44 px controls, a visible focus ring, hidden wins, motion only without reduced-motion', () => {
  assert.match(css, /\.bolsa \.bolsa__mas\s*\{[^}]*width:\s*44px[^}]*height:\s*44px/);
  assert.match(css, /\.bolsa \.bolsa__mas:focus-visible[^{]*\{[^}]*outline/);
  assert.match(css, /\.bolsa \[hidden\]\s*\{\s*display:\s*none\s*!important/);
  const outside = css.replace(/@media \(prefers-reduced-motion: no-preference\)\s*\{[\s\S]*?\n\}\n/, '');
  assert.doesNotMatch(outside.replace(/@keyframes[\s\S]*?\n/, ''), /animation:|transition:/);
  assert.match(css, /@media \(prefers-reduced-motion: no-preference\)[\s\S]*bolsa-entra/);
});

test('animations use transform and opacity only', () => {
  const frames = css.match(/@keyframes bolsa-entra\s*\{[^\n]*\}/)[0];
  assert.match(frames, /opacity/);
  assert.match(frames, /transform/);
  assert.doesNotMatch(frames, /\b(width|height|top|left|margin)\b/);
});

test('cart and drawer explain the next step and use the local empty-bag artwork', () => {
  const page = read('backend/ventas/templates/ventas/tienda/_carrito.html');
  for (const template of [page, html]) {
    assert.ok(template.includes('/img/comercio-v1/vacio-carrito-800.webp'));
    assert.ok(template.includes('El envío se calcula al elegir tu zona.'));
  }
  assert.ok(fs.existsSync(path.resolve(__dirname, '../../public/img/comercio-v1/vacio-carrito-800.webp')));
});
