/**
 * E2E, the payment and the kitchen (rule 1: the order is born paid). Against the preview only:
 * its fake provider answers the pay POST with a 303 to a `preview_<attempt>` URL on
 * checkout.stripe.com (never followed, no network), and this test plays Stripe by posting a
 * signed `checkout.session.completed` to the real webhook. The signing secret is the preview's
 * own file (webhook-secret next to the preview database, stable for one preview run). The refund goes
 * through the preview provider (no network). The panel is entered with this test's own guest
 * invite (/tmp/carni-preview/invite-publico-e2e.txt), or the link the preview printed in its
 * log. Neither the secret nor the invite is ever printed: assertion messages carry statuses and
 * ids only. Run the whole file on one preview run: the attempts live in the
 * server's memory.
 */
import { createHmac, randomUUID } from 'node:crypto';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { BASE, formAction, links, previewIsUp, Visitor } from './cliente.mjs';

/**
 * The preview writes its webhook secret next to its database, once per run: the folder of
 * CARNI_PREVIEW_DB, else Python's temp folder (TMPDIR on macOS, not /tmp). The orchestrator's
 * Checks command uses /tmp/carni-preview. CARNI_E2E_WEBHOOK_SECRET_FILE overrides all of them.
 */
const SECRET_CANDIDATES = [
  process.env.CARNI_E2E_WEBHOOK_SECRET_FILE,
  process.env.CARNI_PREVIEW_DB && join(dirname(process.env.CARNI_PREVIEW_DB), 'webhook-secret'),
  '/tmp/carni-preview/webhook-secret',
  join(process.env.TMPDIR ?? '/tmp', 'carni-preview', 'webhook-secret')
].filter(Boolean);
const SECRET_FILE = SECRET_CANDIDATES.find((file) => existsSync(file)) ?? SECRET_CANDIDATES[0];
const INVITE_FILE = process.env.CARNI_E2E_INVITE_FILE ?? '/tmp/carni-preview/invite-publico-e2e.txt';
const PREVIEW_LOG = process.env.CARNI_E2E_PREVIEW_LOG ?? '/tmp/carni-preview.log';

const up = await previewIsUp();
const skip = !up
  ? 'preview not running on CARNI_E2E_URL'
  : !existsSync(SECRET_FILE)
    ? 'the preview payment door is not enabled (no webhook secret file)'
    : false;

/** Stripe's signature scheme: `t=<seconds>,v1=<hex HMAC-SHA256(secret, "<t>.<body>")>`. */
function signed(body, secret) {
  const t = Math.floor(Date.now() / 1000);
  const v1 = createHmac('sha256', secret).update(`${t}.${body}`).digest('hex');
  return `t=${t},v1=${v1}`;
}

async function postWebhook(event, signature) {
  const body = JSON.stringify(event);
  const response = await fetch(new URL('/pagos/stripe/webhook/', BASE), {
    method: 'POST',
    redirect: 'manual',
    headers: { 'Content-Type': 'application/json', 'Stripe-Signature': signature(body) },
    body
  });
  return response.status;
}

/** A real `disabled` attribute on a fieldset, button or input, not a `disabled:` utility class. */
const DISABLED = /<(fieldset|button|input)\b[^>]*\sdisabled(?=[\s>=])/;

/** The panel's flash messages as plain text (panel/messages.html), safe to show in a failure. */
const flashes = (html) =>
  [...(html.match(/<ul[^>]*>[\s\S]*?<\/ul>/g) ?? [])]
    .flatMap((list) => [...list.matchAll(/<li\b[^>]*>([\s\S]*?)<\/li>/g)])
    .map((match) => match[1].replace(/<[^>]+>/g, '').replace(/\s+/g, ' ').trim())
    .filter((text) => text && !/[A-Za-z0-9]{32,}/.test(text));

const completed = (attempt, amountMinor) => ({
  id: `evt_e2e_${randomUUID()}`,
  type: 'checkout.session.completed',
  data: {
    object: {
      id: `cs_preview_${attempt}`,
      payment_status: 'paid',
      amount_total: amountMinor,
      currency: 'mxn',
      client_reference_id: attempt,
      metadata: { attempt_id: attempt },
      payment_intent: `pi_e2e_${randomUUID()}`
    }
  }
});

/**
 * This test's own guest invite (a 0600 file the orchestrator writes), else the last link the
 * preview printed in its log. Returned as a path; never logged by this test.
 */
function guestPath() {
  for (const file of [INVITE_FILE, PREVIEW_LOG]) {
    const text = existsSync(file) ? readFileSync(file, 'utf8') : '';
    // The printed link carries scheme and host. The access log repeats only the path of every
    // request, failed ones with other tokens included, so a bare path counts only in the invite
    // file: reading it from the log fed a 404 back to the next run.
    const printed = [...text.matchAll(/https?:\/\/[^\s/]+(\/panel\/invitado\/[A-Za-z0-9_-]+\/)/g)].map((m) => m[1]);
    const bare = file === INVITE_FILE ? [...text.matchAll(/\/panel\/invitado\/[A-Za-z0-9_-]+\//g)].map((m) => m[0]) : [];
    const all = printed.length ? printed : bare;
    if (all.length) return all[all.length - 1];
  }
  return null;
}

describe('paying and preparing an order', { skip }, () => {
  const customer = new Visitor();
  const owner = new Visitor();
  const secret = skip ? '' : readFileSync(SECRET_FILE, 'utf8').trim();
  let attempt;
  let amountMinor;
  let shortId;
  let refundOrder;
  let deliveryCode;

  test('the pay button opens the card payment and files no order yet', async () => {
    const catalogue = await customer.get('/productos/');
    const sheet = await customer.get(links(catalogue.html, /^\/productos\/[0-9]+\/$/)[0]);
    const mode = sheet.html.match(/name="mode" value="([a-z]+)"[^>]*data-modo/)[1];
    const fields = { mode, amount: mode === 'money' ? '200' : '1', currency: 'MXN', next: '/carrito/' };
    if (mode === 'weight') fields.unit = 'kg';
    assert.equal((await customer.post(formAction(sheet.html, /data-configurador/), fields)).status, 302);

    const summary = await customer.get('/carrito/resumen/?currency=MXN');
    const total = summary.html.match(/data-pago-total[^>]*>\$([0-9,]+\.[0-9]{2})</)[1].replace(/,/g, '');
    amountMinor = Math.round(Number(total) * 100);

    const pay = await customer.post('/carrito/pedido/', {
      currency: 'MXN',
      customer_name: 'Prueba E2E',
      customer_phone: '4441234567',
      delivery_type: 'pickup',
      notes: ''
    });
    assert.notEqual(
      pay.status,
      429,
      'the checkout throttle (CHECKOUT_THROTTLE_LIMIT per IP per hour) is spent: restart the preview or start it with a higher limit for e2e runs'
    );
    assert.equal(pay.status, 303);
    const match = pay.location?.match(/^https:\/\/checkout\.stripe\.com\/c\/pay\/preview_(.+)$/);
    assert.ok(match, 'the 303 points at the preview checkout');
    attempt = match[1];

    const waiting = await customer.get('/pedido/confirmado/');
    assert.equal(waiting.status, 200);
    assert.match(waiting.html, /Procesando tu pago/);
    assert.doesNotMatch(waiting.html, /Número de pedido/);
  });

  test('a webhook with a wrong signature is refused and creates nothing', async () => {
    const status = await postWebhook(completed(attempt, amountMinor), () => `t=${Math.floor(Date.now() / 1000)},v1=${'0'.repeat(64)}`);
    assert.equal(status, 400);
    const still = await customer.get('/pedido/confirmado/');
    assert.match(still.html, /Procesando tu pago/);
  });

  test('the signed checkout.session.completed creates the paid order', async () => {
    const status = await postWebhook(completed(attempt, amountMinor), (body) => signed(body, secret));
    assert.equal(status, 200);

    const paid = await customer.get('/pedido/confirmado/');
    assert.equal(paid.status, 200);
    assert.match(paid.html, /Pedido pagado/);
    shortId = paid.html.match(/Número de pedido<\/dt><dd[^>]*>([0-9a-f]{8})</)?.[1];
    assert.ok(shortId, 'the thank-you page shows the short id');
    // The customer's one-use code: read from their own page, kept in memory, never printed.
    deliveryCode = paid.html.match(/data-codigo-entrega>([0-9]{6})</)?.[1];
    assert.ok(deliveryCode, 'the thank-you page shows a 6-digit delivery code');
    assert.match(paid.html, /No compartas tu código hasta recibir tu pedido\./);

    const cart = await customer.get('/carrito/');
    assert.doesNotMatch(cart.html, /data-cart-count/, 'the paid cart became the order');
  });

  test('the order is on the board as Pagado, moves to Listo and is delivered with its code', async (context) => {
    const guest = guestPath();
    if (!guest) return context.skip('no guest link in the preview log');
    // The guest link shows a confirmation page; its POST opens the panel session.
    const invite = await owner.get(guest);
    assert.equal(invite.status, 200, 'the guest link page');
    const entered = await owner.post(guest, {});
    assert.equal(entered.status, 302, 'entering the panel');

    const cardOf = (html) => html.match(new RegExp(`<li[^>]*data-order-card="(${shortId}[0-9a-f-]*)"[^>]*data-order-status="([a-z]+)"`));
    let board = await owner.get('/panel/pedidos/');
    assert.equal(board.status, 200);
    let card = cardOf(board.html);
    assert.ok(card, 'the paid order has a card');
    assert.equal(card[2], 'confirmed');
    const orderId = card[1];

    for (const next of ['preparing', 'ready']) {
      const moved = await owner.post(`/panel/pedidos/${orderId}/mover/`, { status: next });
      assert.equal(moved.status, 302, `move to ${next}`);
      board = await owner.get('/panel/pedidos/');
      card = cardOf(board.html);
      assert.equal(card[2], next);
    }

    const modal = board.html.match(new RegExp(`<dialog[^>]*data-ticket-modal="${orderId}"[\\s\\S]*?</dialog>`));
    assert.ok(modal, 'the ticket modal is on the board');
    // The delivery code at the counter: a wrong one counts down, the right one delivers.
    const code = modal[0].match(/<form[^>]*data-code-form[\s\S]*?<\/form>/);
    assert.ok(code, 'data-code-form');
    assert.ok(!DISABLED.test(code[0]), 'the code form is enabled once the order is ready');
    const codeAction = code[0].match(/action="([^"]+)"/)[1];
    const wrongCode = deliveryCode === '000000' ? '111111' : '000000';
    const wrong = await owner.post(codeAction, { order: orderId, code: wrongCode });
    assert.equal(wrong.status, 302);
    assert.match((await owner.get(wrong.location)).html, /data-code-result[\s\S]*?Código incorrecto\. Quedan 4 intentos\./);

    const right = await owner.post(codeAction, { order: orderId, code: deliveryCode });
    assert.equal(right.status, 302);
    board = await owner.get(right.location);
    assert.match(board.html, /Código correcto: pedido entregado\./);
    assert.equal(cardOf(board.html)?.[2], 'delivered');

    const again = await owner.post(codeAction, { order: orderId, code: deliveryCode });
    assert.match((await owner.get(again.location)).html, /Ese código ya se usó\./);
    refundOrder = orderId;
  });

  test('the refund of the delivered order goes to the same card, asks for a reason and happens once', async () => {
    assert.ok(refundOrder, 'needs the order of the previous step');
    const board = await owner.get('/panel/pedidos/');
    const modal = board.html.match(new RegExp(`<dialog[^>]*data-ticket-modal="${refundOrder}"[\\s\\S]*?</dialog>`));
    const refund = modal?.[0].match(/<form[^>]*data-refund[\s\S]*?<\/form>/);
    assert.ok(refund, 'data-refund');
    assert.ok(!DISABLED.test(refund[0]), 'the refund form is enabled');
    const action = refund[0].match(/action="([^"]+)"/)[1];

    const noReason = await owner.post(action, { order: refundOrder, reason: '' });
    assert.equal(noReason.status, 302);
    assert.match((await owner.get(noReason.location)).html, /Escribe el motivo del reembolso\./);

    const done = await owner.post(action, { order: refundOrder, reason: 'Prueba e2e: el cliente canceló' });
    assert.equal(done.status, 302);
    const after = await owner.get(done.location);
    // The order was already delivered (its code validated): the payment goes back to the card
    // and the order stays Entregado. An order still open would be cancelled instead.
    assert.ok(
      after.html.includes('Reembolso completo. Va a la misma tarjeta.'),
      `refund message: ${JSON.stringify(flashes(after.html))}`
    );
    assert.match(after.html, new RegExp(`data-order-card="${refundOrder}"[^>]*data-order-status="delivered"`), 'a delivered order stays delivered');

    const twice = await owner.post(action, { order: refundOrder, reason: 'Prueba e2e: doble clic' });
    assert.equal(twice.status, 302);
    const second = await owner.get(twice.location);
    assert.ok(
      second.html.includes('Ese reembolso ya se pidió o pasa de lo que se cobró.'),
      `second refund message: ${JSON.stringify(flashes(second.html).filter((text) => /eembolso|pedido|cobr/i.test(text)))}`
    );
  });

  test('closing the panel session ends on the goodbye page', async (context) => {
    if (!owner.cookies.size) return context.skip('no panel session');
    const board = await owner.get('/panel/pedidos/');
    const out = formAction(board.html, /action="\/panel\/salir\/"/) ?? '/panel/salir/';
    const left = await owner.post(out, {});
    assert.equal(left.status, 302);
    assert.match(left.location, /\/hasta-pronto\/$/);
    const goodbye = await owner.get(left.location);
    assert.match(goodbye.html, /¡Hasta pronto!/);
  });
});
