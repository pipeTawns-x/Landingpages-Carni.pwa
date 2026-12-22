/**
 * The quote widget of the sheet (backend/ventas/templates/ventas/parciales/_ficha.html).
 *
 * The way the CodePen dPGYMxJ worked (Engram #541): only the fields of the chosen way show, the
 * thickness shows its number, and the summary under the form updates as the customer types. The
 * number is the store's (ventas:producto_cotizar, JSON): the browser describes the line in words
 * and formats what it is told, and never computes a price. The customer picks pesos or dollars
 * ([name="currency"]); the store answers the dollars with the house rate of the panel, and without
 * a valid rate the sheet shows pesos and says so instead of inventing a number. Without this script the form still
 * sends every field, and the cart page shows the price.
 */

type Way = 'weight' | 'money' | 'pieces';
type Currency = 'MXN' | 'USD';

interface WayCopy {
  label: string;
  help: string;
  step: string;
  min: string;
}

const WAYS: Record<Way, WayCopy> = {
  weight: { label: '¿Cuánto quieres?', help: 'Elige kilos, gramos o libras.', step: 'any', min: '0.001' },
  money: { label: '¿Cuánto quieres gastar?', help: 'En pesos: cortamos lo que alcance.', step: 'any', min: '1' },
  pieces: { label: '¿Cuántas piezas?', help: 'Piezas enteras; el peso final lo da la báscula.', step: '1', min: '1' }
};

const MONEY_HELP: Record<Currency, string> = {
  MXN: 'En pesos: cortamos lo que alcance.',
  USD: 'En dólares: cortamos lo que alcance.'
};
const NO_RATE = 'sin tipo de cambio: se cobra en pesos';

const PROMPT = 'Escribe la cantidad para ver tu subtotal.';
const UNAVAILABLE = 'No pudimos calcularlo ahora.';
const UNREACHABLE = `${UNAVAILABLE} El subtotal exacto lo ves en tu carrito.`;
/** Long enough that typing "150" asks once, short enough that the number feels live. */
const DEBOUNCE_MS = 250;

interface Quote {
  total: string;
  kg: string;
  total_usd?: string | null;
  /** Sentences from the store (low stock). A warning, never a block: the line is still sold. */
  avisos?: string[];
  error?: string;
}

const money = (value: string | number): string =>
  Number(value).toLocaleString('es-MX', { style: 'currency', currency: 'MXN' });
const dollars = (value: string | number): string =>
  `US$${Number(value).toLocaleString('es-MX', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export function wireConfigurador(): void {
  const form = document.querySelector<HTMLFormElement>('[data-configurador]');
  const amount = form?.querySelector<HTMLInputElement>('[data-cantidad]');
  const summaryText = form?.querySelector<HTMLElement>('[data-resumen-texto]');
  const summaryPrice = form?.querySelector<HTMLElement>('[data-resumen-precio]');
  if (!form || !amount || !summaryText || !summaryPrice) {
    return;
  }

  // What the box counts: pieces of a cut or whole packages, as Django says in [data-cuenta].
  const byPackage = form.dataset.cuenta === 'paquete';
  const piecesText = (value: string): string =>
    `${value} ${byPackage ? 'paquete' : 'pieza'}${value === '1' ? '' : 's'}`;
  /** Pieces are whole (the store refuses 2.5 with invalid_amount): the sheet never asks for one. */
  const wholePieces = (value: number): string => {
    const lower = Math.max(1, Math.floor(value));
    return `Solo ${byPackage ? 'paquetes enteros' : 'piezas enteras'}: escribe ${lower} o ${lower + 1}.`;
  };

  const label = form.querySelector<HTMLElement>('[data-etiqueta-cantidad]');
  const help = form.querySelector<HTMLElement>('[data-ayuda]');
  const groups = form.querySelectorAll<HTMLElement>('[data-grupo]');
  const thickness = form.querySelector<HTMLInputElement>('[data-grosor]');
  const thicknessValue = form.querySelector<HTMLElement>('[data-grosor-valor]');
  const slider = form.querySelector<HTMLInputElement>('[data-piezas]');
  // The «segundo lote» notice: painted hidden by Django with the WhatsApp link of
  // ventas/negocio.py already written; this only shows it and writes the store's sentences.
  const notice = form.querySelector<HTMLElement>('[data-aviso-stock]');
  const noticeText = notice?.querySelector<HTMLElement>('[data-aviso-texto]');
  const warn = (avisos: string[] = []): void => {
    if (!notice) {
      return;
    }
    notice.hidden = avisos.length === 0;
    if (noticeText) {
      noticeText.textContent = avisos.join(' ');
    }
  };
  const endpoint = form.dataset.cotizar ?? '';

  const mode = (): Way =>
    (form.querySelector<HTMLInputElement>('[data-modo]:checked')?.value as Way | undefined) ?? 'weight';
  const unit = (): string => form.querySelector<HTMLInputElement>('[name="unit"]:checked')?.value ?? 'kg';
  const currency = (): Currency =>
    form.querySelector<HTMLInputElement>('[name="currency"]:checked')?.value === 'USD' ? 'USD' : 'MXN';

  const describe = (): string => {
    const value = amount.value.trim();
    if (!value) {
      return '';
    }
    if (mode() === 'money') {
      return `${currency() === 'USD' ? dollars(value) : money(value)} de corte`;
    }
    if (mode() === 'weight') {
      return `${value} ${unit()}`;
    }
    const pieces = piecesText(value);
    return thickness ? `${pieces} de ${thickness.value}"` : pieces;
  };

  const settle = (text: string, price: string, avisos: string[] = []): void => {
    warn(avisos);
    summaryText.textContent = text;
    summaryPrice.textContent = price;
    summaryPrice.removeAttribute('aria-busy');
  };

  let timer: ReturnType<typeof setTimeout> | undefined;
  let asked = 0;
  let inFlight: AbortController | undefined;

  const quote = (): void => {
    clearTimeout(timer);
    inFlight?.abort();
    const text = describe();
    if (!text || Number(amount.value) <= 0) {
      asked += 1; // an answer still on its way belongs to a question nobody is asking now
      amount.removeAttribute('aria-invalid');
      settle(PROMPT, '');
      return;
    }
    if (mode() === 'pieces' && !Number.isInteger(Number(amount.value))) {
      asked += 1;
      amount.setAttribute('aria-invalid', 'true');
      settle(wholePieces(Number(amount.value)), '');
      return;
    }
    amount.removeAttribute('aria-invalid');
    summaryText.textContent = text;
    summaryPrice.textContent = '…';
    summaryPrice.setAttribute('aria-busy', 'true');

    timer = setTimeout(async () => {
      asked += 1;
      const ticket = asked;
      const params = new URLSearchParams({
        mode: mode(),
        amount: amount.value.trim(),
        currency: currency()
      });
      if (mode() === 'weight') {
        params.set('unit', unit());
      }
      if (mode() === 'pieces' && thickness) {
        params.set('thickness_in', thickness.value);
      }
      inFlight = new AbortController();
      try {
        const response = await fetch(`${endpoint}?${params}`, {
          headers: { Accept: 'application/json' },
          signal: inFlight.signal
        });
        const data = (await response.json()) as Quote;
        if (ticket !== asked) {
          return;
        }
        if (!response.ok) {
          settle(data.error || UNAVAILABLE, '');
          return;
        }
        const kilos = Number(data.kg).toLocaleString('es-MX', { maximumFractionDigits: 3 });
        // A package has no weight of its own (kg 0): its line is just the count.
        const line = mode() === 'weight' || Number(data.kg) <= 0 ? text : `${text} · aprox. ${kilos} kg`;
        const avisos = data.avisos ?? [];
        if (currency() === 'MXN') {
          settle(line, money(data.total), avisos);
        } else if (data.total_usd) {
          settle(line, `${dollars(data.total_usd)} · ${money(data.total)} MXN`, avisos);
        } else {
          settle(`${line} · ${NO_RATE}`, `${money(data.total)} MXN`, avisos);
        }
      } catch (error) {
        // A newer keystroke cancelled this request on purpose: its "…" is still on screen and
        // the next request will replace it, so this is not a failure to report.
        if ((error as Error).name === 'AbortError') {
          return;
        }
        if (ticket === asked) {
          settle(UNREACHABLE, '');
        }
      }
    }, DEBOUNCE_MS);
  };

  const showWay = (): void => {
    const way = WAYS[mode()];
    groups.forEach((group) => {
      group.hidden = group.dataset.grupo !== mode();
    });
    if (label) {
      label.textContent = way.label;
    }
    if (help) {
      help.textContent = mode() === 'money' ? MONEY_HELP[currency()] : way.help;
    }
    amount.step = way.step;
    amount.min = way.min;
    amount.inputMode = mode() === 'pieces' ? 'numeric' : 'decimal';
    if (mode() === 'pieces') {
      wholeStart();
    }
    quote();
  };

  /**
   * Arriving at pieces, the box and the slider must say the same whole number: an empty box starts
   * at one piece (the slider's own start, which it could never "move to"), a weight such as 2.5
   * keeps its whole part, and nothing falls below one.
   */
  const wholeStart = (): void => {
    const typed = Number(amount.value);
    const whole = amount.value.trim() === '' || !Number.isFinite(typed) ? 1 : Math.max(1, Math.floor(typed));
    amount.value = String(whole);
    if (slider) {
      slider.value = String(whole);
      slider.setAttribute('aria-valuetext', piecesText(slider.value));
    }
  };

  form.addEventListener('change', (event) => {
    if ((event.target as Element).matches('[data-modo], [name="currency"]')) {
      showWay();
    } else {
      quote();
    }
  });
  amount.addEventListener('input', () => {
    // The box moves the slider; past the slider's end the slider stays at its end (the range
    // clamps the value), and the box keeps what the customer wrote.
    const typed = Number(amount.value);
    if (slider && Number.isInteger(typed) && typed > 0) {
      slider.value = String(typed);
      slider.setAttribute('aria-valuetext', piecesText(slider.value));
    }
    quote();
  });
  if (slider) {
    slider.addEventListener('input', () => {
      amount.value = slider.value;
      slider.setAttribute('aria-valuetext', piecesText(slider.value));
      quote();
    });
  }
  if (thickness && thicknessValue) {
    thickness.addEventListener('input', () => {
      thicknessValue.textContent = `${thickness.value}"`;
      thickness.setAttribute('aria-valuetext', `${thickness.value} pulgadas`);
      quote();
    });
  }
  showWay();
}
