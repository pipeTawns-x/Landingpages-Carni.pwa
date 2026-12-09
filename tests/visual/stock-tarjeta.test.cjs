/**
 * Live stock on each catalogue card (round 2, rule 2: stock is shown, never refuses a sale). The
 * badge reads the server's `product.stock` and `product.stock_unit` (no endpoint, no threshold
 * yet): "Quedan X kg" or "Quedan N piezas", and at zero "Sin stock: sale en segundo lote" instead
 * of a dead end. The words live once in parciales/_existencias.html (card, landing and sheet
 * include it); the rendered values are pinned by backend's Django tests.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const parciales = path.resolve(__dirname, '../../backend/ventas/templates/ventas/parciales');
const card = fs.readFileSync(path.join(parciales, '_existencias.html'), 'utf8');
const badge = (card.match(/<span class="\{\{ clase \}\}[\s\S]*?<\/span>/) || [''])[0];

test('a card with stock says how much is left, in kilos or in whole pieces', () => {
  assert.match(badge, /Quedan \{\{ producto\.stock\|floatformat:0 \}\} pieza/);
  assert.match(badge, /Quedan \{\{ producto\.stock\|floatformat:"-1" \}\} kg/);
  assert.match(badge, /producto\.stock_unit == "piece"/);
});

test('without stock the card still sells: it says the cut goes in a second batch', () => {
  assert.match(badge, /Sin stock: sale en segundo lote/);
  assert.doesNotMatch(card, /Sin existencias/);
});

test('the owner\'s availability comes before the stock: out until notice, or orderable from a time', () => {
  assert.match(badge, /\{% if producto\.availability == "out_until_notice" %\}Sin stock hasta nuevo aviso/);
  assert.match(badge, /\{% elif producto\.availability == "available_from" %\}Disponible a partir de \{\{ producto\.available_from\|time:"H:i" \}\}/);
  assert.ok(badge.indexOf('out_until_notice') < badge.indexOf('Quedan'), 'availability is checked before the stock');
});

test('the catalogue card includes the shared partial and no longer carries the words', () => {
  const own = fs.readFileSync(path.join(parciales, '_tarjeta_producto.html'), 'utf8');
  assert.match(own, /\{% include "ventas\/parciales\/_existencias\.html" %\}/);
  assert.doesNotMatch(own, /Quedan|Queda /);
});
