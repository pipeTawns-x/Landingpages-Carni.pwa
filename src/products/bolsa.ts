/**
 * The cart drawer of the Django products page (backend/ventas/templates/ventas/parciales/_bolsa.html).
 *
 * It is a native modal <dialog>, so the browser already makes the page inert, keeps the focus
 * inside, closes it with Escape and gives the focus back to the opener. This only adds what the
 * browser does not: the header's cart link opens the drawer instead of navigating (a modified
 * click still navigates, as any link), arriving at #bolsa opens it (a removal that redirects back
 * here keeps it open), the focus lands on the cart button when nothing holds it after closing
 * (Safari does not focus a link on click, so the browser has nothing to give back to), and the
 * light dismiss works where `closedby` is missing.
 *
 * It also keeps the drawer honest about money: when it opens, the cart is read from the server as
 * JSON (`data-url-bolsa`) and every line is drawn with the price and the total the STORE quotes.
 * Changing a line (- / +) or removing it posts to the server's own addresses and redraws from the
 * answer. No number is ever computed here: if the server gives no price, the drawer says the store
 * calculates it. If any request fails, the plain forms of the page keep working.
 */

export interface BolsaLinea {
  producto_id: number;
  nombre: string;
  url: string;
  imagen?: string | null;
  cantidad: string;
  nota?: string;
  precio?: string | null;
  modo?: 'weight' | 'money' | 'pieces';
  monto?: string;
  unidad?: string;
  grosor?: string | null;
  actualizar?: string;
  quitar?: string;
}
export interface BolsaPayload {
  total_lineas: number;
  total?: string | null;
  lineas: BolsaLinea[];
}

const NO_PRICE = 'Lo calcula la carnicería';

/** Display only: the server's text ("200.00") as pesos. Never used to add or multiply. */
export function pesos(text: string | null | undefined): string | null {
  if (text == null || text === '' || Number.isNaN(Number(text))) {
    return null;
  }
  return new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' }).format(Number(text));
}

/** The step of the - / + buttons, by how the line was asked. The server validates the result. */
export function paso(linea: BolsaLinea): number {
  if (linea.modo === 'money') return 50;
  if (linea.modo === 'pieces') return 1;
  return linea.unidad === 'g' ? 250 : 0.5;
}

/** The new amount as the text the server reads: no float noise ("0.30000000000000004"). */
export function siguiente(linea: BolsaLinea, direccion: 1 | -1): string | null {
  const next = Math.round((Number(linea.monto) + direccion * paso(linea)) * 1000) / 1000;
  return next > 0 ? String(next) : null;
}

function pressedOutside(event: MouseEvent, dialog: HTMLDialogElement): boolean {
  const box = dialog.getBoundingClientRect();
  return (
    event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom
  );
}

/** A press and a release outside the panel close the drawer; a text selection that ends there does not. */
function lightDismissFallback(dialog: HTMLDialogElement): void {
  if ('closedBy' in HTMLDialogElement.prototype) {
    return;
  }
  let pressStartedOutside = false;
  dialog.addEventListener('pointerdown', (event) => {
    pressStartedOutside = pressedOutside(event, dialog);
  });
  dialog.addEventListener('pointerup', (event) => {
    if (pressStartedOutside && pressedOutside(event, dialog)) {
      dialog.close();
    }
  });
}

/** A photo that does not load leaves the tile with the product's initial, never an empty square. */
function showTileWhenPhotoFails(dialog: HTMLDialogElement): () => void {
  const fallBack = (image: HTMLImageElement): void => {
    const tile = image.parentElement?.querySelector<HTMLElement>('.bolsa__inicial');
    if (tile) {
      image.hidden = true;
      tile.hidden = false;
    }
  };
  const photos = (): HTMLImageElement[] => [...dialog.querySelectorAll<HTMLImageElement>('.bolsa__foto img')];
  photos().forEach((image) => image.addEventListener('error', () => fallBack(image)));
  // A lazy photo may already have failed before this ran: the caller looks again when the drawer opens.
  return () => photos().forEach((image) => image.complete && image.naturalWidth === 0 && fallBack(image));
}

const isPlainClick = (event: MouseEvent): boolean =>
  event.button === 0 && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey;

function el<K extends keyof HTMLElementTagNameMap>(tag: K, className?: string, text?: string): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/** An icon of the page's own sprite, cloned from the close button so no namespace is spelled here. */
function icono(id: string): SVGElement | null {
  const base = document.querySelector<SVGElement>('.bolsa__cerrar svg');
  const svg = base?.cloneNode(true) as SVGElement | undefined;
  svg?.querySelector('use')?.setAttribute('href', `#${id}`);
  return svg ?? null;
}

/** Draws one line from the server's JSON, with textContent only: nothing from the data is parsed as HTML. */
export function dibujarLinea(linea: BolsaLinea): HTMLLIElement {
  const item = el('li', 'bolsa__linea');
  item.dataset.producto = String(linea.producto_id);

  const foto = el('div', 'bolsa__foto');
  const inicial = el('span', 'bolsa__inicial', (linea.nombre[0] ?? '').toUpperCase());
  inicial.setAttribute('aria-hidden', 'true');
  if (linea.imagen) {
    const img = el('img');
    img.src = linea.imagen;
    img.alt = '';
    img.width = 72;
    img.height = 72;
    img.decoding = 'async';
    inicial.hidden = true;
    foto.append(img);
  }
  foto.append(inicial);

  const detalle = el('div', 'bolsa__detalle');
  const nombre = el('a', 'bolsa__nombre', linea.nombre);
  nombre.href = linea.url;
  detalle.append(nombre, el('p', 'bolsa__cantidad', linea.cantidad));
  const precio = pesos(linea.precio);
  const price = el('p', 'bolsa__precio', precio ?? NO_PRICE);
  price.dataset.precio = '';
  if (!precio) price.classList.add('bolsa__precio--pendiente');
  detalle.append(price);

  if (linea.actualizar && linea.modo && linea.monto) {
    const paso1 = el('div', 'bolsa__paso');
    paso1.setAttribute('role', 'group');
    paso1.setAttribute('aria-label', `Cantidad de ${linea.nombre}`);
    for (const [dir, signo, etiqueta] of [[-1, '−', 'Quitar un poco de'], [1, '+', 'Agregar un poco más de']] as const) {
      const boton = el('button', 'bolsa__mas', signo);
      boton.type = 'button';
      boton.dataset.paso = String(dir);
      boton.setAttribute('aria-label', `${etiqueta} ${linea.nombre}`);
      if (dir === -1 && siguiente(linea, -1) === null) boton.disabled = true;
      paso1.append(boton);
      if (dir === -1) paso1.append(el('span', 'bolsa__paso-valor', linea.cantidad));
    }
    detalle.append(paso1);
  }
  if (linea.nota) detalle.append(el('p', 'bolsa__nota', `“${linea.nota}”`));

  const quitar = el('button', 'bolsa__quitar');
  quitar.type = 'button';
  quitar.dataset.quitar = linea.quitar ?? '';
  quitar.setAttribute('aria-label', `Quitar ${linea.nombre} del pedido`);
  const trash = icono('i-trash');
  if (trash) quitar.append(trash);
  else quitar.textContent = '×';

  item.append(foto, detalle, quitar);
  return item;
}

/** Paints the drawer from the cart the server returned. */
export function dibujar(dialog: HTMLDialogElement, cart: BolsaPayload, lineas: Map<string, BolsaLinea>): void {
  const q = <T extends HTMLElement>(selector: string): T | null => dialog.querySelector<T>(selector);
  const count = cart.lineas.length;
  const palabra = count === 1 ? '1 producto' : `${count} productos`;
  let list = q<HTMLUListElement>('[data-bolsa-lineas]');
  if (!list && count) {
    list = el('ul', 'bolsa__lineas');
    list.setAttribute('role', 'list');
    list.dataset.bolsaLineas = '';
    q('.bolsa__cuerpo')?.prepend(list);
  }
  lineas.clear();
  if (list) {
    list.replaceChildren(
      ...cart.lineas.map((linea) => {
        lineas.set(String(linea.producto_id), linea);
        return dibujarLinea(linea);
      }),
    );
  }
  const cuenta = q('[data-bolsa-cuenta]');
  if (cuenta) cuenta.textContent = count ? palabra : 'Sin productos';
  const pedido = q('[data-bolsa-pedido]');
  if (pedido) pedido.textContent = palabra;
  const total = q('[data-bolsa-total]');
  if (total) total.textContent = pesos(cart.total) ?? NO_PRICE;
  const vacio = q('[data-bolsa-vacio]');
  if (vacio) vacio.hidden = count > 0;
  const con = q('[data-bolsa-con]');
  if (con) con.hidden = count === 0;
  const sin = q('[data-bolsa-sin]');
  if (sin) sin.hidden = count > 0;
  document.querySelectorAll('[data-cart-count]').forEach((badge) => {
    badge.textContent = String(count);
    badge.toggleAttribute('hidden', count === 0);
  });
}

function wireLineas(dialog: HTMLDialogElement): () => Promise<void> {
  const lineas = new Map<string, BolsaLinea>();
  const url = dialog.dataset.urlBolsa;
  const token = (): string => dialog.querySelector<HTMLInputElement>('[data-csrf]')?.value ?? '';
  const estado = (text: string): void => {
    const live = dialog.querySelector('[data-bolsa-estado]');
    if (live) live.textContent = text;
  };
  const busy = (on: boolean): void => {
    dialog.querySelector('.bolsa__panel')?.toggleAttribute('aria-busy', on);
  };

  const read = async (): Promise<void> => {
    if (!url) return;
    try {
      const response = await fetch(url, { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
      if (response.ok) dibujar(dialog, (await response.json()) as BolsaPayload, lineas);
    } catch {
      // The lines the page painted stay; the total says the store calculates it.
    }
  };

  const write = async (address: string, body: URLSearchParams, ok: string): Promise<boolean> => {
    busy(true);
    try {
      const response = await fetch(address, {
        method: 'POST',
        body,
        credentials: 'same-origin',
        headers: { Accept: 'application/json', 'X-CSRFToken': token() },
      });
      const data = (await response.json().catch(() => null)) as { ok?: boolean; mensaje?: string; error?: string; carrito?: BolsaPayload } | null;
      if (response.ok && data?.carrito) {
        dibujar(dialog, data.carrito, lineas);
        estado(ok);
        return true;
      }
      estado(data?.error ?? 'No se pudo cambiar el pedido. Inténtalo otra vez.');
      return false;
    } catch {
      estado('No se pudo cambiar el pedido. Revisa tu conexión.');
      return false;
    } finally {
      busy(false);
    }
  };

  dialog.addEventListener('click', (event) => {
    const target = (event.target as HTMLElement).closest<HTMLElement>('[data-paso], [data-quitar]');
    const row = target?.closest<HTMLElement>('.bolsa__linea');
    const linea = row ? lineas.get(row.dataset.producto ?? '') : undefined;
    if (!target || !linea) return;
    if (target.dataset.quitar !== undefined && linea.quitar) {
      void write(linea.quitar, new URLSearchParams(), `${linea.nombre} salió del pedido.`).then(() => {
        // The row is gone: the focus goes to the next action, never to the page behind.
        const next = dialog.querySelector<HTMLElement>('[data-paso], [data-quitar], .bolsa__principal:not([hidden])');
        (next ?? dialog.querySelector<HTMLElement>('.bolsa__cerrar'))?.focus();
      });
    } else if (target.dataset.paso && linea.actualizar && linea.modo) {
      const amount = siguiente(linea, Number(target.dataset.paso) > 0 ? 1 : -1);
      if (amount === null) return;
      const body = new URLSearchParams({ mode: linea.modo, amount, unit: linea.unidad ?? '', note: linea.nota ?? '' });
      if (linea.grosor) body.set('thickness_in', linea.grosor);
      const dir = target.dataset.paso;
      void write(linea.actualizar, body, `${linea.nombre}: cantidad actualizada.`).then(() =>
        dialog.querySelector<HTMLElement>(`[data-producto="${linea.producto_id}"] [data-paso="${dir}"]`)?.focus(),
      );
    }
  });
  // Without a priced line there is nothing to act on: the plain forms of the page still work.
  dialog.addEventListener('submit', (event) => {
    const form = event.target as HTMLFormElement;
    const row = form.closest<HTMLElement>('.bolsa__linea');
    const linea = row ? lineas.get(row.dataset.producto ?? '') : undefined;
    if (!linea?.quitar || form.method !== 'post') return;
    event.preventDefault();
    void write(linea.quitar, new URLSearchParams(), `${linea.nombre} salió del pedido.`);
  });
  return read;
}

export function wireBolsa(): void {
  const dialog = document.getElementById('bolsa') as HTMLDialogElement | null;
  const trigger = document.getElementById('cartBtn');
  if (!dialog || !trigger || typeof dialog.showModal !== 'function') {
    return;
  }

  const open = (): void => {
    if (!dialog.open) {
      dialog.showModal();
    }
    photosCheck();
    trigger.setAttribute('aria-expanded', 'true');
    void readCart();
  };

  const photosCheck = showTileWhenPhotoFails(dialog);
  const readCart = wireLineas(dialog);
  trigger.setAttribute('aria-expanded', 'false');
  trigger.addEventListener('click', (event) => {
    if (!isPlainClick(event)) {
      return;
    }
    event.preventDefault();
    open();
  });

  dialog.addEventListener('close', () => {
    trigger.setAttribute('aria-expanded', 'false');
    void Promise.resolve().then(() => {
      const holder = document.activeElement;
      if (!holder || holder === document.body) {
        trigger.focus();
      }
    });
  });

  lightDismissFallback(dialog);

  // Restrict the swipe to the header so scrolling the list never dismisses it.
  const handle = dialog.querySelector<HTMLElement>('.bolsa__cabeza');
  let origin: Touch | undefined;
  handle?.addEventListener('touchstart', event => {
    origin = event.touches.length === 1 ? event.touches[0] : undefined;
  }, { passive: true });
  handle?.addEventListener('touchcancel', () => { origin = undefined; });
  handle?.addEventListener('touchend', event => {
    const end = event.changedTouches[0];
    if (origin && end && origin.identifier === end.identifier && matchMedia('(max-width: 40rem)').matches) {
      const dy = end.clientY - origin.clientY;
      if (dy > 56 && dy > Math.abs(end.clientX - origin.clientX)) dialog.close();
    }
    origin = undefined;
  }, { passive: true });
}
