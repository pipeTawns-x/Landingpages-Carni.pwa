/**
 * Rule 2 (stock never refuses a sale) and rule 1 (the order is born paid) in the store's
 * templates, checked on the files (the views and their JSON are backend's tests):
 * - the sheet paints the «segundo lote» notice hidden, with the WhatsApp link of
 *   ventas/negocio.py and a message already written; src/products/configurador.ts shows it;
 * - each cart row with a stock warning explains it and offers the same WhatsApp button;
 * - the confirmation page has a «procesando tu pago» state that reads no order, because before
 *   the signed webhook there is none.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const read = (file) => fs.readFileSync(path.resolve(__dirname, '../..', file), 'utf8');
const WHATSAPP = /href="\{\{ negocio\.whatsapp_href \}\}\?text=\{\{ [^}]+\|urlencode \}\}"/;

test('the sheet paints the low-stock notice hidden, with the business WhatsApp and a written message', () => {
  const html = read('backend/ventas/templates/ventas/parciales/_ficha.html');
  const notice = html.match(/<div[^>]*data-aviso-stock[\s\S]*?<\/div>/);
  assert.ok(notice, '_ficha.html has no [data-aviso-stock]');
  assert.match(notice[0], /data-aviso-stock[^>]*hidden/);
  assert.match(notice[0], /data-aviso-texto/);
  assert.match(notice[0], /segundo lote/);
  assert.match(notice[0], WHATSAPP);
  assert.match(notice[0], /data-aviso-whatsapp/);
});

test('a cart or summary row with a stock warning explains the second batch and offers WhatsApp', () => {
  const notice = read('backend/ventas/templates/ventas/tienda/_aviso_stock.html');
  assert.match(notice, /\{% if row\.warnings %\}/);
  assert.match(notice, /\{% for warning in row\.warnings %\}/);
  assert.match(notice, /segundo lote/);
  assert.match(notice, WHATSAPP);
  for (const page of ['_carrito.html', '_resumen.html']) {
    assert.match(read(`backend/ventas/templates/ventas/tienda/${page}`), /\{% include "ventas\/tienda\/_aviso_stock\.html" %\}/, page);
  }
});

test('the confirmation page waits for the payment without reading an order', () => {
  const html = read('backend/ventas/templates/ventas/tienda/pedido_confirmado.html');
  const waiting = html.match(/\{% if processing %\}([\s\S]*?)\{% else %\}/);
  assert.ok(waiting, 'pedido_confirmado.html has no {% if processing %} branch');
  assert.match(waiting[1], /Procesando tu pago/);
  assert.doesNotMatch(waiting[1], /order\./);
  assert.doesNotMatch(html, /pendiente de confirmación/);
});

test('the paid page shows the delivery code with the warning not to share it', () => {
  const html = read('backend/ventas/templates/ventas/tienda/pedido_confirmado.html');
  const paid = html.slice(html.indexOf('{% else %}'));
  const block = paid.match(/\{% if delivery_code %\}([\s\S]*?)\{% endif %\}/);
  assert.ok(block, 'the paid branch never shows delivery_code');
  assert.match(block[1], /data-codigo-entrega[^>]*>\{\{ delivery_code \}\}</);
  assert.match(block[1], /\{\{ delivery_code_warning\|capfirst \}\}/);
  assert.doesNotMatch(html.slice(0, html.indexOf('{% else %}')), /delivery_code/, 'no code while processing');
});
