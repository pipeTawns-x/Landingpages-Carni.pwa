/**
 * The final total of the purchase summary (ventas/tienda/_resumen.html): when the customer picks
 * pickup, or a delivery and its zone, the page asks the store for the total
 * (POST /carrito/total/, checkout:carrito_total) and writes what it answers: the shipping, the
 * total and the amount on the pay button. The browser never adds a number; without an answer
 * the button says only "Pagar con tarjeta" and the note about the zone stays.
 */
import { afterEach, beforeEach, describe, expect, jest, test } from '@jest/globals';
import { wireSummaryTotal } from '../resumen-total';

const PAGE = `
  <form id="pedido" data-order-form data-total-endpoint="/carrito/total/" data-currency="MXN">
    <input type="hidden" name="csrfmiddlewaretoken" value="tok-123">
    <select name="delivery_type" data-delivery-type>
      <option value="pickup" selected>Recoger en tienda</option>
      <option value="delivery">Envío a domicilio</option>
    </select>
    <select name="zone_id" data-zone-field>
      <option value="">Elige tu zona</option>
      <option value="3">Centro · $50.00 MXN</option>
    </select>
  </form>
  <div data-pago aria-live="polite">
    <p data-pago-subtotal>$215.00</p>
    <div data-pago-envio-fila hidden><span data-pago-envio></span></div>
    <p data-pago-total>$215.00</p>
    <p data-pago-nota>El envío se suma al elegir tu zona.</p>
  </div>
  <button type="submit" form="pedido" data-pagar>Pagar con tarjeta</button>`;

const q = <T extends Element>(selector: string): T => document.querySelector(selector) as T;
let fetchMock: jest.MockedFunction<typeof fetch>;
const answer = (body: unknown, ok = true): void => {
  fetchMock.mockResolvedValueOnce({ ok, status: ok ? 200 : 400, json: async () => body } as Response);
};
const quote = (overrides: Record<string, unknown> = {}) => ({
  currency: 'MXN',
  subtotal_mxn: '215.00',
  delivery: { type: 'pickup', zone: null, fee_mxn: '0.00', free_shipping: false, free_shipping_from_mxn: null },
  total_mxn: '215.00',
  total_usd: null,
  payable: true,
  blocking: [],
  ...overrides
});
const flush = async (): Promise<void> => {
  for (let i = 0; i < 6; i += 1) await Promise.resolve();
};
const choose = (selector: string, value: string): void => {
  const select = q<HTMLSelectElement>(selector);
  select.value = value;
  select.dispatchEvent(new Event('change', { bubbles: true }));
};
const sent = (call: number) => {
  const [url, init] = fetchMock.mock.calls[call] as [string, RequestInit];
  return { url, init, body: JSON.parse(String(init.body)) };
};

describe('wireSummaryTotal', () => {
  beforeEach(() => {
    document.body.innerHTML = PAGE;
    fetchMock = jest.fn<typeof fetch>();
    global.fetch = fetchMock;
  });
  afterEach(() => {
    document.body.innerHTML = '';
  });

  test('on load, pickup: the store total goes on the button and the zone note goes away', async () => {
    answer(quote());
    wireSummaryTotal();
    await flush();

    const { url, init, body } = sent(0);
    expect(url).toBe('/carrito/total/');
    expect(init.method).toBe('POST');
    expect((init.headers as Record<string, string>)['X-CSRFToken']).toBe('tok-123');
    expect(body).toEqual({ currency: 'MXN', delivery: { type: 'pickup', zone_id: null } });
    expect(q('[data-pagar]').textContent).toBe('Pagar $215.00 MXN');
    expect(q('[data-pago-total]').textContent).toBe('$215.00');
    expect(q<HTMLElement>('[data-pago-envio-fila]').hidden).toBe(true);
    expect(q<HTMLElement>('[data-pago-nota]').hidden).toBe(true);
  });

  test('a delivery with its zone shows the shipping and the total the store answered', async () => {
    answer(quote());
    answer(
      quote({
        delivery: { type: 'delivery', zone: { id: 3, name: 'Centro' }, fee_mxn: '50.00', free_shipping: false, free_shipping_from_mxn: '800.00' },
        // Deliberately not 215 + 50: the page writes the store's number, it never adds.
        total_mxn: '266.00'
      })
    );
    wireSummaryTotal();
    await flush();

    choose('[data-delivery-type]', 'delivery');
    choose('[data-zone-field]', '3');
    await flush();

    expect(sent(1).body).toEqual({ currency: 'MXN', delivery: { type: 'delivery', zone_id: 3 } });
    expect(q<HTMLElement>('[data-pago-envio-fila]').hidden).toBe(false);
    expect(q('[data-pago-envio]').textContent).toBe('$50.00 · Centro');
    expect(q('[data-pago-total]').textContent).toBe('$266.00');
    expect(q('[data-pagar]').textContent).toBe('Pagar $266.00 MXN');
  });

  test('free shipping reads «Gratis»', async () => {
    answer(quote());
    answer(
      quote({
        delivery: { type: 'delivery', zone: { id: 3, name: 'Centro' }, fee_mxn: '0.00', free_shipping: true, free_shipping_from_mxn: '200.00' },
        total_mxn: '215.00'
      })
    );
    wireSummaryTotal();
    await flush();
    choose('[data-delivery-type]', 'delivery');
    choose('[data-zone-field]', '3');
    await flush();

    expect(q('[data-pago-envio]').textContent).toBe('Gratis · Centro');
  });

  test('a delivery without a zone asks nothing: the button loses its amount and the note returns', async () => {
    answer(quote());
    wireSummaryTotal();
    await flush();

    choose('[data-delivery-type]', 'delivery');
    await flush();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(q('[data-pagar]').textContent).toBe('Pagar con tarjeta');
    expect(q<HTMLElement>('[data-pago-nota]').hidden).toBe(false);
    expect(q<HTMLElement>('[data-pago-envio-fila]').hidden).toBe(false);
    expect(q('[data-pago-envio]').textContent).toBe('Elige tu zona');
  });

  test('when the store refuses or cannot answer, no amount is shown on the button', async () => {
    answer({ error: 'Esa zona no tiene envío por ahora.', code: 'invalid_zone' }, false);
    wireSummaryTotal();
    await flush();

    expect(q('[data-pagar]').textContent).toBe('Pagar con tarjeta');
    expect(q<HTMLElement>('[data-pago-nota]').hidden).toBe(false);
    expect(q('[data-pago-nota]').textContent).toBe('Esa zona no tiene envío por ahora.');

    fetchMock.mockRejectedValueOnce(new Error('offline'));
    choose('[data-delivery-type]', 'pickup');
    await flush();
    expect(q('[data-pagar]').textContent).toBe('Pagar con tarjeta');
  });

  test('a page without the summary is left alone', () => {
    document.body.innerHTML = '<p>nada</p>';
    expect(() => wireSummaryTotal()).not.toThrow();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
