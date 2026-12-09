/**
 * The Louis Vuitton search of the Django pages (#564): trending terms, recent searches in
 * `carni_busquedas_v1` (at most five), live suggestions from the store's own endpoint, links to
 * Django routes, and the three ways out (the X, Escape, a tap outside, the last one native).
 */
import { afterEach, beforeEach, describe, expect, jest, test } from '@jest/globals';
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { LupaTienda } from '../LupaTienda';

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const CLAVE = 'carni_busquedas_v1';
let host: HTMLDivElement;
let root: Root;
let cerrar: jest.Mock;

function mount(inicial = ''): void {
  cerrar = jest.fn();
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
  act(() => root.render(<LupaTienda accion="/productos/" alCerrar={cerrar as () => void} endpoint="/buscar/" inicial={inicial} />));
}

const field = (): HTMLInputElement => host.querySelector('input[name="q"]') as HTMLInputElement;
const popin = (): HTMLElement => host.querySelector('[data-lupa-popin]') as HTMLElement;

function type(value: string): void {
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!;
  act(() => {
    setter.call(field(), value);
    field().dispatchEvent(new Event('input', { bubbles: true }));
  });
}

beforeEach(() => {
  window.localStorage.clear();
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  jest.useRealTimers();
  jest.restoreAllMocks();
});

describe('LupaTienda', () => {
  test('the field is a GET form to the catalogue, with «Búsquedas de tendencias» as links', () => {
    mount();
    const form = host.querySelector('form')!;
    expect(form.getAttribute('action')).toBe('/productos/');
    expect(form.getAttribute('method')).toBe('get');
    expect(form.getAttribute('role')).toBe('search');
    expect(field().type).toBe('search');
    expect(host.querySelector('a.site-search__catalogo')?.getAttribute('href')).toBe('/productos/');
    expect(host.textContent).toContain('Búsquedas de tendencias');
    const hrefs = Array.from(popin().querySelectorAll<HTMLAnchorElement>('a.lupa__termino')).map((a) => a.getAttribute('href'));
    expect(hrefs).toEqual(['/productos/?q=arrachera', '/productos/?q=rib%20eye', '/productos/?q=pollo', '/productos/?q=promos']);
  });

  test('the recent searches show at most five, whatever the storage holds', () => {
    window.localStorage.setItem(CLAVE, JSON.stringify(['uno', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete']));
    mount();
    expect(host.querySelectorAll('[data-lupa-recientes] li')).toHaveLength(5);
    expect(host.querySelector('[data-lupa-recientes]')!.textContent).not.toContain('seis');
  });

  test('a recent search can be removed', () => {
    window.localStorage.setItem(CLAVE, JSON.stringify(['uno', 'dos']));
    mount();
    act(() => host.querySelector<HTMLButtonElement>('[aria-label="Quitar «uno» de recientes"]')!.click());
    expect(JSON.parse(window.localStorage.getItem(CLAVE)!)).toEqual(['dos']);
  });

  test('sending the form remembers the term first, once, and never keeps more than five', () => {
    window.localStorage.setItem(CLAVE, JSON.stringify(['a1', 'a2', 'a3', 'a4', 'bis']));
    mount();
    type('bis');
    act(() => {
      host.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    });
    expect(JSON.parse(window.localStorage.getItem(CLAVE)!)).toEqual(['bis', 'a1', 'a2', 'a3', 'a4']);
  });

  test('one letter is not remembered', () => {
    mount();
    type('b');
    act(() => {
      host.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    });
    expect(window.localStorage.getItem(CLAVE)).toBeNull();
  });

  test('live suggestions come from the store endpoint and link to Django routes', async () => {
    jest.useFakeTimers();
    const fetchMock = jest.fn(async () => ({
      json: async () => ({
        resultados: [{ nombre: 'Bistec de res', url: '/productos/12/', precio: '189.00', unidad: 'kg', imagen: '/img/b.webp' }]
      })
    }));
    (globalThis as unknown as { fetch: unknown }).fetch = fetchMock;
    mount();
    type('bis');
    await act(async () => {
      await jest.advanceTimersByTimeAsync(400);
    });
    const url = String((fetchMock.mock.calls[0] as unknown[])[0]);
    expect(url).toContain('/buscar/?q=bis');
    const link = host.querySelector<HTMLAnchorElement>('.site-search__result')!;
    expect(link.getAttribute('href')).toBe('/productos/12/');
    expect(link.textContent).toContain('Bistec de res');
    expect(host.innerHTML).not.toContain('products.html');
    expect(host.querySelector('[aria-live="polite"]')!.textContent).toBe('1 sugerencia.');
  });

  test('the X and Escape ask the popover to close', () => {
    mount();
    act(() => host.querySelector<HTMLButtonElement>('[data-search-close]')!.click());
    expect(cerrar).toHaveBeenCalledTimes(1);
    act(() => {
      field().dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    });
    expect(cerrar).toHaveBeenCalledTimes(2);
  });

  test('the popin is capped by its own class, and the heading names the dialog', () => {
    mount();
    expect(popin().className).toContain('site-search__popin');
    expect(host.querySelector('#store-search-title')!.textContent).toBe('Buscar cortes y productos');
  });

  test('with an empty field the popin opens straight on the trends: no instruction line, and the results list exists', () => {
    mount();
    expect(host.textContent).not.toContain('Escribe al menos');
    expect(host.querySelector('[aria-live="polite"]')!.textContent).toBe('');
    expect(host.querySelector('#store-search-results')!.tagName).toBe('UL');
    expect(host.textContent).toContain('Búsquedas de tendencias');
  });

  test('a term carried over from the page is not searched until the visitor edits it', () => {
    jest.useFakeTimers();
    const fetchMock = jest.fn(async () => ({ json: async () => ({ resultados: [] }) }));
    (globalThis as unknown as { fetch: unknown }).fetch = fetchMock;
    mount('bis');
    act(() => jest.advanceTimersByTime(1000));
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

test('the brand and close control sit outside the icon-free search field', () => {
  mount();
  expect(host.querySelector('form svg')).toBeNull();
  expect(host.querySelector('form [data-search-close]')).toBeNull();
  expect(host.querySelector('.site-search__brand')?.textContent).toContain('EL SEÑOR DE LA MISERICORDIA');
});
