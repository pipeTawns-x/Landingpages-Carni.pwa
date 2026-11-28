/**
 * The order form of the summary step (ventas/tienda/_resumen.html; the cart page only edits the
 * lines and leads here) under rule 1: nothing is filed
 * before the payment. POST ventas:tienda_pedido opens Stripe Checkout (303), so the form is a
 * payment form: card only (no payment-method select), the delivery zone of `delivery_zones` for a
 * delivery (`zone_id`, listed from the `zones` context), and no promise of an unpaid order.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const html = fs.readFileSync(
  path.resolve(__dirname, '../../backend/ventas/templates/ventas/tienda/_resumen.html'),
  'utf8'
);
const form = (html.match(/<form id="pedido"[\s\S]*?<\/form>/) || [''])[0];

test('the order form asks no payment method: the card is the only one', () => {
  assert.ok(form, 'no #pedido form');
  assert.doesNotMatch(form, /name="payment_method"/);
});

test('a delivery picks its zone from the zones the store delivers to', () => {
  assert.match(form, /<select name="zone_id"[^>]*data-zone-field/);
  assert.match(form, /\{% for zone in zones %\}<option value="\{\{ zone\.pk \}\}"/);
  assert.match(form, /\{\{ zone\.name \}\}/);
  assert.match(form, /order_form\.zone_id\.errors/);
});

test('the button pays, and no text promises an unpaid order', () => {
  assert.match(html, /form="pedido"[^>]*>Pagar con tarjeta</);
  assert.doesNotMatch(html, /pendiente de confirmación/);
  assert.doesNotMatch(html, /Enviar pedido a la tienda/);
});
