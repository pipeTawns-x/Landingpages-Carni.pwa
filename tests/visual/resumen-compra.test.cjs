/**
 * The purchase summary step (round 2: «página de resumen de compra con el botón de pagar»).
 * /carrito/ edits the lines and leads to /carrito/resumen/ (ventas:carrito_resumen); the summary
 * shows the lines read-only with their store price, asks the customer's data and carries the only
 * pay button. Both pages show where the customer is in the two steps.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const read = (file) =>
  fs.readFileSync(path.resolve(__dirname, '../../backend/ventas/templates/ventas/tienda', file), 'utf8');

test('the cart page edits the lines and leads to the summary, without the order form', () => {
  const cart = read('_carrito.html');
  assert.doesNotMatch(cart, /id="pedido"/);
  assert.doesNotMatch(cart, /Pagar con tarjeta/);
  assert.match(cart, /href="\{% url 'ventas:carrito_resumen' %\}\?currency=\{\{ currency \}\}"[^>]*>Continuar al resumen</);
  assert.match(cart, /ventas:tienda_actualizar/);
});

test('the summary lists the lines read-only, with their price and a way back to edit them', () => {
  const summary = read('_resumen.html');
  assert.match(summary, /\{% for row in rows %\}/);
  assert.match(summary, /row\.quote\.line_total_mxn/);
  assert.doesNotMatch(summary, /ventas:tienda_actualizar|ventas:tienda_quitar/);
  assert.match(summary, /href="\{% url 'ventas:carrito' %\}[^"]*"[^>]*>Editar carrito</);
});

test('the summary carries the data form and the one pay button, and its page loads the delivery toggle', () => {
  const summary = read('_resumen.html');
  assert.match(summary, /<form id="pedido" method="post" action="\{% url 'ventas:tienda_pedido' %\}"/);
  assert.match(summary, /form="pedido" data-pagar[^>]*>Pagar con tarjeta</);
  assert.match(summary, /data-total-endpoint="\{% url 'checkout:carrito_total' %\}"/);
  for (const hook of ['data-pago-total', 'data-pago-envio-fila', 'data-pago-envio', 'data-pago-nota']) {
    assert.match(summary, new RegExp(hook), hook);
  }
  assert.doesNotMatch(summary, /se recalcula al pagar/);
  assert.match(read('../../../../../src/entry/shell.ts'), /wireSummaryTotal\(\);/);
  const page = read('resumen.html');
  assert.match(page, /\{% include "ventas\/tienda\/_resumen\.html" %\}/);
  assert.match(page, /tienda\/carrito\.js/);
});

test('both steps say where the customer is', () => {
  for (const [file, current] of [['_carrito.html', 'Carrito'], ['_resumen.html', 'Resumen y pago']]) {
    const html = read(file);
    assert.match(html, /<ol[^>]*aria-label="Pasos de la compra"/, file);
    assert.match(html, new RegExp(`aria-current="step"[^>]*>[^<]*${current}`), file);
  }
});
