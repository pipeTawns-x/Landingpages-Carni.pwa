/**
 * The result of the cash close while it is counted: beside each box, if what was written matches,
 * is missing or is left over. The drawer also holds the change of the opening, less what was taken
 * out. It only tells: the store works the result out again when the close is sent (ventas/corte.py).
 */
import { normalizarCantidad } from '../../lib/solicitudLinea';

const PESOS = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' });

/** Cents, or null when the box is empty or does not hold an amount. */
export function cents(written: string): number | null {
  const typed = normalizarCantidad(written.trim().replace(/^\$/, ''));
  return /^\d+(\.\d+)?$/.test(typed) ? Math.round(Number(typed) * 100) : null;
}

export function verdict(difference: number, dollars = false): string {
  if (difference === 0) return 'Cuadra';
  const amount = `${dollars ? 'US' : ''}${PESOS.format(Math.abs(difference) / 100)}`;
  return difference < 0 ? `Faltan ${amount}` : `Sobran ${amount}`;
}

function show(place: Element | null, difference: number | null, dollars = false) {
  if (!(place instanceof HTMLElement)) return;
  place.textContent = difference === null ? '' : verdict(difference, dollars);
  place.dataset.estado = difference === null ? '' : difference === 0 ? 'cuadra' : difference < 0 ? 'falta' : 'sobra';
}

export function wireCorte(root: ParentNode = document) {
  const form = root.querySelector<HTMLFormElement>('form[data-corte]');
  if (!form) return;
  const box = (name: string) => form.querySelector<HTMLInputElement>(`[name="${name}"]`)?.value ?? '';

  const update = () => {
    let sum: number | null = null;
    for (const row of form.querySelectorAll<HTMLElement>('[data-forma]')) {
      const method = row.dataset.forma ?? '';
      const dollars = method === 'dolares';
      let expected = Math.round(Number(row.dataset.vendido) * 100);
      if (method === 'efectivo') {
        expected += (cents(box('opening_cash')) ?? 0) - (cents(box('cash_out')) ?? 0);
        const place = row.querySelector('[data-debe]');
        if (place) place.textContent = PESOS.format(expected / 100);
      }
      const counted = method ? cents(box(`counted_${method}`)) : null;
      const difference = counted === null ? null : counted - expected;
      show(row.querySelector('[data-resultado]'), difference, dollars);
      if (difference !== null && !dollars) sum = (sum ?? 0) + difference;
    }
    show(form.querySelector('[data-suma]'), sum);
  };

  form.addEventListener('input', update);
  update();
}
