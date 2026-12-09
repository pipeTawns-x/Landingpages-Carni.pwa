/**
 * Whole pieces on the sheet of a product (round 3, Eduardo: "el selector de piezas enteras"): the
 * horizontal slider and the number box move together, and the UI never sends a decimal amount
 * for pieces (the server already refuses one with "Las piezas van en números enteros").
 *
 * Runs with the host node and the jsdom already in node_modules (no install): node 26 strips the
 * types of src/products/configurador.ts when it is imported. The Jest file next to the script
 * (src/products/__tests__/configurador.test.tsx) pins the rest of the widget.
 */
const { test, beforeEach, afterEach } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { JSDOM } = require('jsdom');

const root = path.resolve(__dirname, '../..');
const SOURCE = pathToFileURL(path.join(root, 'src/products/configurador.ts')).href;
const FICHA = fs.readFileSync(
  path.join(root, 'backend/ventas/templates/ventas/parciales/_ficha.html'),
  'utf8'
);

const FORM = `
  <form data-configurador data-cotizar="/productos/7/cotizar/" method="post">
    <input type="radio" name="mode" value="weight" data-modo checked>
    <input type="radio" name="mode" value="pieces" data-modo>
    <label for="cantidad" data-etiqueta-cantidad>Cantidad</label>
    <input id="cantidad" name="amount" type="number" min="0.001" step="any" required data-cantidad>
    <fieldset data-grupo="weight"><input type="radio" name="unit" value="kg" checked></fieldset>
    <div data-grupo="pieces" hidden>
      <input type="range" min="1" max="24" step="1" value="1" data-piezas aria-label="Piezas">
    </div>
    <p data-ayuda>ayuda</p>
    <div data-resumen><strong data-resumen-precio></strong><p data-resumen-texto></p></div>
  </form>`;

let dom;
let requests;

beforeEach(async () => {
  dom = new JSDOM(`<!doctype html><body>${FORM}</body>`, { pretendToBeVisual: true });
  for (const name of ['window', 'document', 'HTMLElement', 'Element', 'Event', 'AbortController']) {
    Object.defineProperty(globalThis, name, { value: dom.window[name] ?? globalThis[name], configurable: true, writable: true });
  }
  requests = [];
  globalThis.fetch = async (url) => {
    requests.push(String(url));
    return { ok: true, json: async () => ({ total: '10.00', kg: '0.500' }) };
  };
  const { wireConfigurador } = await import(`${SOURCE}?t=${Math.random()}`);
  wireConfigurador();
});

afterEach(() => dom.window.close());

const $ = (selector) => dom.window.document.querySelector(selector);
const pick = (mode) => {
  const radio = $(`[data-modo][value="${mode}"]`);
  radio.checked = true;
  radio.dispatchEvent(new dom.window.Event('change', { bubbles: true }));
};
const type = (value) => {
  $('[data-cantidad]').value = value;
  $('[data-cantidad]').dispatchEvent(new dom.window.Event('input', { bubbles: true }));
};
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

test('choosing pieces with nothing typed starts at one piece in the box and on the slider', () => {
  pick('pieces');

  assert.equal($('[data-cantidad]').value, '1');
  assert.equal($('[data-piezas]').value, '1');
  assert.equal($('[data-piezas]').getAttribute('aria-valuetext'), '1 pieza');
});

test('choosing pieces after typing a decimal weight keeps only the whole part, on box and slider', () => {
  type('2.5');
  pick('pieces');

  assert.equal($('[data-cantidad]').value, '2');
  assert.equal($('[data-piezas]').value, '2');
});

test('choosing pieces after a whole number carries it to the slider', () => {
  type('6');
  pick('pieces');

  assert.equal($('[data-cantidad]').value, '6');
  assert.equal($('[data-piezas]').value, '6');
});

test('a weight below one piece rounds up to one, never to zero', () => {
  type('0.4');
  pick('pieces');

  assert.equal($('[data-cantidad]').value, '1');
});

test('in pieces the box only accepts whole numbers and the form refuses a decimal', () => {
  pick('pieces');
  type('2.5');

  assert.equal($('[data-cantidad]').step, '1');
  assert.equal($('form').checkValidity(), false);
  type('3');
  assert.equal($('form').checkValidity(), true);
});

test('no request for pieces ever carries a decimal amount', async () => {
  pick('pieces');
  type('2.5');
  await wait(320);
  type('2.');
  type('3');
  $('[data-piezas]').value = '4';
  $('[data-piezas]').dispatchEvent(new dom.window.Event('input', { bubbles: true }));
  await wait(320);

  assert.ok(requests.length > 0, 'the whole numbers were asked');
  for (const url of requests) {
    const amount = new URL(url, 'http://x').searchParams.get('amount');
    assert.match(amount, /^\d+$/, url);
  }
});

test('the slider belongs to no field of the form: only the box is sent', () => {
  const slider = FICHA.match(/<input type="range"[^>]*data-piezas[^>]*>/)[0];
  assert.doesNotMatch(slider, /\sname=/);
  assert.match(slider, /step="1"/);
  assert.match(slider, /min="1"/);
});
