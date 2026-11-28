/**
 * The final total of the purchase summary (backend/ventas/templates/ventas/tienda/_resumen.html).
 *
 * When the customer picks pickup, or a delivery and its zone, this asks the store for the total
 * of the session cart (POST /carrito/total/, checkout:carrito_total, body
 * `{"currency", "delivery": {"type", "zone_id"}}`) and writes what it answers: the shipping, the
 * total and the amount on the pay button. The browser never adds or rounds a number. Without an
 * answer (no zone yet, a refusal, no network) the button says only "Pagar con tarjeta" and the
 * note stays; the server quotes again when the payment is opened. No inline style, CSP 'self'.
 */

interface Quote {
  total_mxn: string | null;
  total_usd: string | null;
  delivery: {
    type: string;
    zone: { id: number; name: string } | null;
    fee_mxn: string | null;
    free_shipping: boolean;
  };
}

const PAY = 'Pagar con tarjeta';
const PICK_ZONE = 'Elige tu zona';
const UNREACHABLE = 'No pudimos calcular el total ahora; se calcula al pagar.';

const money = (value: string): string =>
  Number(value).toLocaleString('es-MX', { style: 'currency', currency: 'MXN' });

export function wireSummaryTotal(root: Document = document): void {
  const form = root.querySelector<HTMLFormElement>('form[data-order-form][data-total-endpoint]');
  const type = form?.querySelector<HTMLSelectElement>('[data-delivery-type]');
  const zone = form?.querySelector<HTMLSelectElement>('[data-zone-field]');
  const button = root.querySelector<HTMLElement>('[data-pagar]');
  const total = root.querySelector<HTMLElement>('[data-pago-total]');
  const shippingRow = root.querySelector<HTMLElement>('[data-pago-envio-fila]');
  const shipping = root.querySelector<HTMLElement>('[data-pago-envio]');
  const note = root.querySelector<HTMLElement>('[data-pago-nota]');
  if (!form || !type || !button || !total || !shippingRow || !shipping || !note) {
    return;
  }
  const endpoint = form.dataset.totalEndpoint ?? '';
  const currency = form.dataset.currency ?? 'MXN';
  const token = form.querySelector<HTMLInputElement>('[name="csrfmiddlewaretoken"]')?.value ?? '';
  const noteText = note.textContent ?? '';
  let asked = 0;
  let inFlight: AbortController | undefined;

  /** No server total: no amount on the button, and the note says why. */
  const unknown = (message: string = noteText): void => {
    button.textContent = PAY;
    note.textContent = message;
    note.hidden = false;
  };

  const show = (quote: Quote): void => {
    if (!quote.total_mxn) {
      unknown();
      return;
    }
    const delivery = quote.delivery;
    shippingRow.hidden = delivery.type !== 'delivery';
    if (delivery.type === 'delivery') {
      const fee = delivery.free_shipping || !delivery.fee_mxn ? 'Gratis' : money(delivery.fee_mxn);
      shipping.textContent = delivery.zone ? `${fee} · ${delivery.zone.name}` : fee;
    }
    total.textContent = money(quote.total_mxn);
    button.textContent = `Pagar ${money(quote.total_mxn)} MXN`;
    note.hidden = true;
  };

  const ask = async (): Promise<void> => {
    inFlight?.abort();
    asked += 1;
    const ticket = asked;
    const delivery = type.value;
    const zoneId = zone?.value ? Number(zone.value) : null;
    if (delivery === 'delivery' && zoneId === null) {
      shippingRow.hidden = false;
      shipping.textContent = PICK_ZONE;
      unknown();
      return;
    }
    inFlight = new AbortController();
    try {
      const response = await fetch(endpoint, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRFToken': token },
        body: JSON.stringify({ currency, delivery: { type: delivery, zone_id: zoneId } }),
        signal: inFlight.signal
      });
      const body = (await response.json()) as Quote & { error?: string };
      if (ticket !== asked) {
        return;
      }
      if (!response.ok) {
        unknown(body.error || UNREACHABLE);
        return;
      }
      show(body);
    } catch (error) {
      if ((error as Error).name !== 'AbortError' && ticket === asked) {
        unknown(UNREACHABLE);
      }
    }
  };

  form.addEventListener('change', (event) => {
    if ((event.target as Element).matches('[data-delivery-type], [data-zone-field]')) {
      void ask();
    }
  });
  void ask();
}
