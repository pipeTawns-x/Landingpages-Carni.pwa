/**
 * E2E, HTTP layer: the customer's path through the real Django store of the preview, step by
 * step, each step asserting its status and what the page shows. Rule 1 (the order is born paid)
 * and rule 2 (stock never refuses) are checked where the customer sees them. Run with
 * `node --test tests/e2e/` while the preview runs; without it, every test skips.
 */
import { before, describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { formAction, links, previewIsUp, Visitor } from './cliente.mjs';

const up = await previewIsUp();

describe('the store, from the landing to the cart', { skip: !up && 'preview not running on CARNI_E2E_URL' }, () => {
  const visitor = new Visitor();
  let productPath;

  before(async () => {
    await visitor.get('/');
  });

  test('the landing answers with the shared header, the offers and the contact', async () => {
    const page = await visitor.get('/');
    assert.equal(page.status, 200);
    for (const marker of ['id="cartBtn"', 'id="site-contact"', 'id="ofertas"', 'id="contacto"', 'id="preguntas"']) {
      assert.ok(page.html.includes(marker), marker);
    }
    assert.doesNotMatch(page.html, /<section[^>]*(id|class)="[^"]*asador/i, 'no grill section');
  });

  test('the catalogue lists products with their live stock and links to each sheet', async () => {
    const page = await visitor.get('/productos/');
    assert.equal(page.status, 200);
    assert.match(page.html, /Quedan [0-9.]+ (kg|pieza)|Sin stock: sale en segundo lote/);
    assert.doesNotMatch(page.html, /Sin existencias/);
    productPath = links(page.html, /^\/productos\/[0-9]+\/$/)[0];
    assert.ok(productPath, 'a product sheet link');
  });

  test('a sheet quotes on the server and adds the line to the session cart', async () => {
    const sheet = await visitor.get(productPath);
    assert.equal(sheet.status, 200);
    const action = formAction(sheet.html, /data-configurador/);
    assert.ok(action, 'the add-to-cart form');
    const mode = sheet.html.match(/name="mode" value="([a-z]+)"[^>]*data-modo/)[1];
    const fields = { mode, amount: mode === 'money' ? '200' : '1', currency: 'MXN', next: '/carrito/' };
    if (mode === 'weight') fields.unit = 'kg';

    const added = await visitor.post(action, fields);
    assert.equal(added.status, 302);

    const cart = await visitor.get('/carrito/');
    assert.equal(cart.status, 200);
    assert.match(cart.html, /data-cart-count[^>]*>1</);
    assert.match(cart.html, /\$[0-9,]+\.[0-9]{2} <span[^>]*>MXN/);
  });

  test('the cart leads to the summary, which carries the data form and the only pay button', async () => {
    const cart = await visitor.get('/carrito/');
    assert.doesNotMatch(cart.html, /id="pedido"/);
    const next = links(cart.html, /^\/carrito\/resumen\/\?currency=/)[0];
    assert.ok(next, 'Continuar al resumen');

    const summary = await visitor.get(next);
    assert.equal(summary.status, 200);
    assert.match(summary.html, /<form id="pedido"[^>]*action="\/carrito\/pedido\/"/);
    assert.match(summary.html, /name="zone_id"/);
    assert.doesNotMatch(summary.html, /name="payment_method"/);
    assert.match(summary.html, />Pagar con tarjeta</);
  });

  test('a payment with missing data comes back to the summary with the errors, and files nothing', async () => {
    const refused = await visitor.post('/carrito/pedido/', { currency: 'MXN', customer_name: '', customer_phone: '', delivery_type: 'pickup' });
    assert.equal(refused.status, 200);
    assert.match(refused.html, /Resumen de compra/);
    assert.match(refused.html, /Revisa los datos marcados/);
    const cart = await visitor.get('/carrito/');
    assert.match(cart.html, /data-cart-count[^>]*>1</, 'the cart stays until paid');
  });

  test('an empty cart has no summary: it goes back to the cart', async () => {
    const stranger = new Visitor();
    const summary = await stranger.get('/carrito/resumen/');
    assert.equal(summary.status, 302);
    assert.match(summary.location, /\/carrito\/$/);
  });

  test('2.5 pieces are refused by the server', async (context) => {
    const catalogue = await visitor.get('/productos/');
    let piecesAction = null;
    for (const path of links(catalogue.html, /^\/productos\/[0-9]+\/$/).slice(0, 30)) {
      const sheet = await visitor.get(path);
      if (/name="mode" value="pieces"/.test(sheet.html)) {
        piecesAction = formAction(sheet.html, /data-configurador/);
        break;
      }
    }
    if (!piecesAction) return context.skip('no piece product in the first 30 sheets');
    const quote = piecesAction.replace(/\/carrito\/agregar\/([0-9]+)\/$/, '/productos/$1/cotizar/');
    const response = await visitor.get(`${quote}?mode=pieces&amount=2.5&currency=MXN`);
    assert.equal(response.status, 400);
  });
});

describe('closing a session', { skip: !up && 'preview not running on CARNI_E2E_URL' }, () => {
  test('the goodbye page runs no script and sends the person to the sign-in with salir=1', async () => {
    const page = await new Visitor().get('/hasta-pronto/');
    assert.equal(page.status, 200);
    assert.doesNotMatch(page.html, /<script/);
    assert.match(page.html, /<meta http-equiv="refresh" content="5;url=\/acceso\/\?salir=1">/);
    assert.match(page.html, /href="\/acceso\/\?salir=1"/);
  });

  test('the sign-in it lands on says the session is closed', async () => {
    const page = await new Visitor().get('/acceso/?salir=1');
    assert.equal(page.status, 200);
    assert.match(page.html, /Cerraste tu sesión\./);
  });
});
