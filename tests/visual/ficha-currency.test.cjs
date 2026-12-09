/**
 * The product sheet's contract with the store (docs/contratos/pagos-y-entrega.md §0.3): the
 * add-to-cart POST (ventas:tienda_agregar) carries the `currency` the customer picked, so a money
 * line keeps its currency; the live quote (ventas:producto_cotizar) sends it too, from
 * src/products/configurador.ts, and the browser never pins pesos or computes a price.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '../..');
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8');

test('the add-to-cart form carries the currency radios, with the page currency checked', () => {
  const html = read('backend/ventas/templates/ventas/parciales/_ficha.html');
  const form = html.match(/<form[^>]*action="\{% url 'ventas:tienda_agregar'[\s\S]*?<\/form>/);
  assert.ok(form, 'the sheet has no add-to-cart form');
  assert.match(form[0], /<input type="radio" name="currency" value="\{\{ value \}\}"\{% if value == currency %\} checked\{% endif %\}/);
});

test('the live quote sends the picked currency and never pins pesos', () => {
  const source = read('src/products/configurador.ts');
  const params = source.match(/new URLSearchParams\(\{[^}]*\}\)/);
  assert.ok(params, 'configurador.ts builds no quote parameters');
  assert.match(params[0], /currency: currency\(\)/);
  assert.doesNotMatch(params[0], /'MXN'/);
});
