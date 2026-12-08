/**
 * The one header of the Django pages (ventas/parciales/_cabecera.html, _buscar.html): the bar
 * that turns black and shrinks the wordmark on scroll, and the live suggestions of the search,
 * which must be written as text, never as HTML.
 */
import { afterEach, beforeEach, describe, expect, jest, test } from '@jest/globals';
import { governSiteHeader, initSiteShell, wireSearchSuggestions } from '../site-shell';
import { initEmbers } from '../embers';

const SEARCH = `
  <div id="site-search" popover data-search-endpoint="/buscar/">
    <input name="q" type="search">
    <p data-search-status></p>
    <ul data-search-results></ul>
  </div>`;

function frame(): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, 20));
}

test('the public shell activates the accessible text roll without replacing navigation links', () => {
  document.body.innerHTML = '<nav><a class="site-menu__link" href="/productos/">Productos</a></nav>';
  const link = document.querySelector('a')!;
  initSiteShell();
  expect(link.getAttribute('aria-label')).toBe('Productos');
  expect(link.querySelectorAll('.rodar__letra')).toHaveLength(9);
  expect(link.getAttribute('href')).toBe('/productos/');
});

describe('governSiteHeader', () => {
  beforeEach(() => {
    document.body.innerHTML = '<header data-site-header class="main-header site-header"></header>';
    Object.defineProperty(window, 'scrollY', { configurable: true, value: 0, writable: true });
  });

  test('the bar is transparent and full size at the top of a page without film', () => {
    governSiteHeader();
    const header = document.querySelector('header')!;

    expect(header.classList.contains('is-solid')).toBe(false);
    expect(header.classList.contains('is-compact')).toBe(false);
  });

  test('once the page scrolls the bar turns black and the wordmark shrinks', async () => {
    governSiteHeader();
    (window as unknown as { scrollY: number }).scrollY = 200;
    window.dispatchEvent(new Event('scroll'));
    await frame();
    const header = document.querySelector('header')!;

    expect(header.classList.contains('is-solid')).toBe(true);
    expect(header.classList.contains('is-compact')).toBe(true);
  });
});

describe('wireSearchSuggestions', () => {
  const realFetch = global.fetch;

  beforeEach(() => {
    jest.useFakeTimers();
    document.body.innerHTML = SEARCH;
  });

  afterEach(() => {
    jest.useRealTimers();
    global.fetch = realFetch;
  });

  function type(text: string): void {
    const input = document.querySelector<HTMLInputElement>('input[name="q"]')!;
    input.value = text;
    input.dispatchEvent(new Event('input'));
  }

  test('one letter asks nothing and explains why', () => {
    const fetchMock = jest.fn();
    global.fetch = fetchMock as unknown as typeof fetch;
    wireSearchSuggestions();

    type('a');
    jest.runAllTimers();

    expect(fetchMock).not.toHaveBeenCalled();
    expect(document.querySelector('[data-search-status]')!.textContent).toContain('dos letras');
  });

  test('the real products come from the endpoint and are written as text, never as HTML', async () => {
    const fetchMock = jest.fn(async () => ({
      json: async () => ({
        resultados: [
          {
            nombre: '<img src=x onerror=alert(1)>Arrachera',
            url: '/productos/7/',
            precio: '289.00',
            unidad: 'kg',
            imagen: '/img/products/arrachera.webp'
          }
        ]
      })
    }));
    global.fetch = fetchMock as unknown as typeof fetch;
    wireSearchSuggestions();

    type('arra');
    jest.advanceTimersByTime(200);
    jest.useRealTimers();
    await frame();

    const url = (fetchMock.mock.calls[0] as unknown as [URL])[0];
    expect(String(url)).toContain('/buscar/?q=arra');
    const link = document.querySelector<HTMLAnchorElement>('[data-search-results] a')!;
    expect(link.getAttribute('href')).toBe('/productos/7/');
    expect(link.querySelectorAll('img')).toHaveLength(1); // the product photo only
    expect(link.textContent).toContain('<img src=x onerror=alert(1)>Arrachera');
    expect(link.textContent).toContain('$289.00 / kg');
    expect(document.querySelector('[data-search-status]')!.textContent).toBe('1 sugerencia.');
  });
});

describe('initEmbers', () => {
  test('a page that asks for embers gets one hidden layer under its content', () => {
    document.body.innerHTML = '<main>Hola</main>';
    document.body.setAttribute('data-embers', '');

    const stop = initEmbers();
    const layers = document.querySelectorAll('canvas.embers-layer');

    expect(layers).toHaveLength(1);
    expect(layers[0].getAttribute('aria-hidden')).toBe('true');
    expect(document.body.firstElementChild).toBe(layers[0]);
    stop();
    document.body.removeAttribute('data-embers');
  });

  test('a page that does not ask gets no layer', () => {
    document.body.innerHTML = '<main>Hola</main>';

    initEmbers();

    expect(document.querySelectorAll('canvas')).toHaveLength(0);
  });
});
