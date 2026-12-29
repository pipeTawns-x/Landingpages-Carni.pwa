import { afterEach, beforeEach, expect, jest, test } from '@jest/globals';
import { wireMoreProducts } from '../ver-mas';

type Read = (url: string) => Promise<string>;

/** A catalogue page as Django paints it: the cards, the counter and the link to the next tray. */
const page = (ids: number[], next = '', total = 40, seen = ids.length) => `
<ul data-product-grid data-total="${total}" data-seen="${seen}">${ids
  .map(id => `<li data-product-id="${id}"><a href="/productos/${id}/">Agregar</a></li>`)
  .join('')}</ul>
<p role="status" data-product-status>${seen} de ${total} productos.</p>
<nav>${
  next
    ? `<a data-more-products href="/productos/?despues=${next}&q=res" data-more-from="/api/v1/productos/?despues=${next}&q=res">Ver más</a>`
    : ''
}</nav>`;
const ids = () =>
  Array.from(document.querySelectorAll('[data-product-id]'), el => el.getAttribute('data-product-id'));
const more = () => document.querySelector<HTMLAnchorElement>('[data-more-products]');
const status = () => document.querySelector('[data-product-status]')!.textContent;
const retry = () => document.querySelector<HTMLButtonElement>('[data-product-retry]');
const settle = () => new Promise(resolve => setTimeout(resolve, 0));
const reader = () => jest.fn<Read>();

beforeEach(() => {
  window.history.replaceState(null, '');
  window.scrollTo = jest.fn() as unknown as typeof window.scrollTo;
});
afterEach(() => {
  Reflect.deleteProperty(window, 'IntersectionObserver');
  jest.restoreAllMocks();
});

test('appends each tray once from the API, counts what is seen and removes the exhausted link', async () => {
  document.body.innerHTML = page([11, 12], 'a', 4);
  const firstCard = document.querySelector('[data-product-id]');
  const read = reader()
    .mockResolvedValueOnce(page([12, 13], 'b', 4))
    .mockResolvedValueOnce(page([14], '', 4));
  wireMoreProducts(document, read);
  const click = () => more()!.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));

  expect(click()).toBe(false);
  click();
  await settle();

  expect(ids()).toEqual(['11', '12', '13']);
  expect(status()).toBe('3 de 4 productos.');
  expect(more()!.getAttribute('href')).toContain('/productos/?despues=b');
  expect(document.querySelector('[data-product-id]')).toBe(firstCard);
  expect(document.activeElement?.getAttribute('href')).toBe('/productos/13/');
  click();
  await settle();
  expect(ids()).toEqual(['11', '12', '13', '14']);
  expect(status()).toBe('4 de 4 productos.');
  expect(read.mock.calls.map(([url]) => url)).toEqual([
    '/api/v1/productos/?despues=a&q=res',
    '/api/v1/productos/?despues=b&q=res',
  ]);
  expect(more()).toBeNull();
});

test('opened in the middle of the list, the counter goes on from there', async () => {
  document.body.innerHTML = page([13, 14], 'c', 40, 14);
  wireMoreProducts(document, reader().mockResolvedValue(page([15, 16], 'd')));

  more()!.click();
  await settle();

  expect(status()).toBe('16 de 40 productos.');
});

test('a tray that arrives marks its cards so they can come in softly', async () => {
  document.body.innerHTML = page([1], 'a');
  wireMoreProducts(document, reader().mockResolvedValue(page([2], 'b')));

  more()!.click();
  expect(document.querySelector('[data-product-status]')!.hasAttribute('data-loading')).toBe(true);
  await settle();

  expect(document.querySelector('[data-product-id="2"]')!.classList).toContain('producto-card--llega');
  expect(document.querySelector('[data-product-id="1"]')!.classList).not.toContain('producto-card--llega');
  expect(document.querySelector('[data-product-status]')!.hasAttribute('data-loading')).toBe(false);
});

test('a failure keeps the cards and offers to try again, which goes on where it was', async () => {
  document.body.innerHTML = page([1], 'a');
  const read = reader().mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(page([2], 'b'));
  wireMoreProducts(document, read);

  more()!.click();
  await settle();

  expect(ids()).toEqual(['1']);
  expect(status()).toBe('No pudimos cargar más productos.');
  expect(retry()!.textContent).toBe('Intentar otra vez');
  retry()!.click();
  await settle();
  expect(ids()).toEqual(['1', '2']);
  expect(status()).toBe('2 de 40 productos.');
  expect(retry()).toBeNull();
});

test('a browser that refuses to remember the list still shows the tray', async () => {
  document.body.innerHTML = page([1], 'a');
  wireMoreProducts(document, reader().mockResolvedValue(page([2], 'b')));
  jest.spyOn(window.history, 'replaceState').mockImplementation(() => {
    throw new Error('SecurityError');
  });

  more()!.click();
  await settle();

  expect(ids()).toEqual(['1', '2']);
  expect(status()).toBe('2 de 40 productos.');
  expect(retry()).toBeNull();
});

test('told to slow down, it stops asking and says so', async () => {
  document.body.innerHTML = page([1], 'a');
  let notify = () => {};
  class Observer {
    watching = false;
    constructor(callback: (entries: { isIntersecting: boolean }[]) => void) {
      // Like the browser's: nothing is told after disconnect.
      notify = () => {
        if (this.watching) callback([{ isIntersecting: true }]);
      };
    }
    observe() {
      this.watching = true;
    }
    disconnect() {
      this.watching = false;
    }
  }
  Object.defineProperty(window, 'IntersectionObserver', { configurable: true, value: Observer });
  const fetch = jest
    .fn<(url: string, options: RequestInit) => Promise<{ ok: boolean; status: number }>>()
    .mockResolvedValue({ ok: false, status: 429 });
  Object.defineProperty(window, 'fetch', { configurable: true, value: fetch });
  wireMoreProducts();

  notify();
  await settle();
  notify();
  await settle();

  expect(fetch).toHaveBeenCalledTimes(1);
  expect(fetch).toHaveBeenCalledWith('/api/v1/productos/?despues=a&q=res', {
    credentials: 'same-origin',
    headers: { Accept: 'text/html' },
  });
  expect(status()).toBe('Vas muy rápido. Espera un minuto e intenta otra vez.');
  expect(retry()).not.toBeNull();
});

test('near the link it loads by itself, without moving focus or loading twice', async () => {
  document.body.innerHTML = page([1], 'a');
  let notify: () => void = () => {
    throw Error('observer not installed');
  };
  const disconnect = jest.fn();
  class Observer {
    constructor(callback: (entries: { isIntersecting: boolean }[]) => void) {
      notify = () => callback([{ isIntersecting: true }]);
    }
    observe() {}
    disconnect = disconnect;
  }
  Object.defineProperty(window, 'IntersectionObserver', { configurable: true, value: Observer });
  const read = reader().mockResolvedValue(page([2]));
  wireMoreProducts(document, read);

  notify();
  notify();
  await settle();

  expect(read).toHaveBeenCalledTimes(1);
  expect(ids()).toEqual(['1', '2']);
  expect(document.activeElement).toBe(document.body);
  expect(disconnect).toHaveBeenCalled();
});

test('wiring the catalogue twice still asks for the next tray once', async () => {
  document.body.innerHTML = page([1], 'a');
  const read = reader().mockResolvedValue(page([2]));
  wireMoreProducts(document, read);
  wireMoreProducts(document, read);

  more()!.click();
  await settle();

  expect(read).toHaveBeenCalledTimes(1);
  expect(ids()).toEqual(['1', '2']);
});

/** Load two trays, leave for a sheet, and come back to the page as Django painted it. */
async function leaveAndComeBack(): Promise<void> {
  document.body.innerHTML = page([1], 'a');
  wireMoreProducts(document, reader().mockResolvedValue(page([2], 'b')));
  more()!.click();
  await settle();
  Object.defineProperty(window, 'scrollY', { configurable: true, value: 900 });
  document.querySelector<HTMLAnchorElement>('[data-product-id="2"] a')!.addEventListener('click', e => e.preventDefault());
  document.querySelector<HTMLAnchorElement>('[data-product-id="2"] a')!.click();
  Object.defineProperty(window, 'scrollY', { configurable: true, value: 0 });
  document.body.innerHTML = page([1], 'a');
}

test('going back to the list shows what was loaded, where the person was', async () => {
  await leaveAndComeBack();
  const read = reader().mockResolvedValue(page([3]));

  wireMoreProducts(document, read);

  expect(ids()).toEqual(['1', '2']);
  expect(status()).toBe('2 de 40 productos.');
  expect(window.scrollTo).toHaveBeenCalledWith(0, 900);
  expect(read).not.toHaveBeenCalled();
  more()!.click();
  await settle();
  expect(read).toHaveBeenCalledWith('/api/v1/productos/?despues=b&q=res');
  expect(ids()).toEqual(['1', '2', '3']);
});

test('reloading the page starts the list again', async () => {
  await leaveAndComeBack();
  Object.defineProperty(window.performance, 'getEntriesByType', {
    configurable: true,
    value: () => [{ type: 'reload' }],
  });

  wireMoreProducts(document, reader());

  expect(ids()).toEqual(['1']);
  Reflect.deleteProperty(window.performance, 'getEntriesByType');
});
