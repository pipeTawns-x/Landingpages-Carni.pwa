/**
 * Guard against a template losing its content (round 2 incident: a scripted edit flattened
 * _carrito.html onto 5 lines; the page still "worked" for a substring check). Each guarded
 * template must keep a minimum number of lines, end with its closing tag, and keep every part
 * the customer needs. A failure here means the file was damaged, not restyled.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const read = (file) =>
  fs.readFileSync(path.resolve(__dirname, '../../backend/ventas/templates/ventas/tienda', file), 'utf8');

const GUARDED = {
  '_carrito.html': {
    minLines: 80,
    parts: [
      /<ol [^>]*aria-label="Pasos de la compra"/,
      /\{% for row in rows %\}/,
      /\{% include "ventas\/tienda\/_aviso_stock\.html" %\}/,
      /ventas:tienda_actualizar/,
      /ventas:tienda_quitar/,
      />TOTAL</,
      /data-currency-form/,
      />Continuar al resumen</,
      /Tu carrito está vacío\./
    ]
  },
  '_resumen.html': {
    minLines: 80,
    parts: [
      /<ol [^>]*aria-label="Pasos de la compra"/,
      /\{% for row in rows %\}/,
      /\{% include "ventas\/tienda\/_aviso_stock\.html" %\}/,
      />Editar carrito</,
      /<form id="pedido"/,
      /name="customer_name"/,
      /name="customer_phone"/,
      /name="zone_id"/,
      /name="delivery_address"/,
      />A PAGAR</,
      /data-pagar/
    ]
  }
};

for (const [file, guard] of Object.entries(GUARDED)) {
  test(`${file} keeps its lines and every part of the page`, () => {
    const html = read(file);
    const lines = html.split('\n');
    assert.ok(lines.length >= guard.minLines, `${file} has ${lines.length} lines (minimum ${guard.minLines})`);
    assert.ok(lines.every((line) => line.length <= 400), `${file} has a line over 400 characters: was it flattened?`);
    assert.match(html.trimEnd(), /<\/section>$/, `${file} must end with its closing </section>`);
    for (const part of guard.parts) {
      assert.match(html, part, `${file} lost ${part}`);
    }
  });
}
