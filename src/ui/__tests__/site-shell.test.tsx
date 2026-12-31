/**
 * The one header of the Django pages (ventas/parciales/_cabecera.html, _buscar.html): the bar
 * that turns black and shrinks the wordmark on scroll, and the live suggestions of the search,
 * which must be written as text, never as HTML.
 */
import { afterEach, beforeEach, describe, expect, jest, test } from '@jest/globals';
import { governSiteHeader, initSiteShell, wireSearchSuggestions } from '../site-shell';
import { initEmbers } from '../embers';
import { iniciales, pintarRetrato, traerRetrato } from '../retrato';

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

describe('the person in the header and in the menu', () => {
  const realFetch = global.fetch;
  const CABECERA = `
    <a href="/acceso/" aria-label="Mi cuenta" data-mi-cuenta data-retrato id="barra">
      <span data-retrato-foto><svg></svg></span><span data-retrato-corto>Mi cuenta</span></a>
    <a href="/acceso/" data-mi-cuenta data-retrato id="tarjeta">
      <span data-retrato-foto><svg></svg></span><strong data-retrato-nombre>Mi cuenta</strong>
      <span data-retrato-zona>Tus compras y tus puntos</span></a>`;
  const barra = () => document.getElementById('barra')!;
  const tarjeta = () => document.getElementById('tarjeta')!;
  const contesta = (ok: boolean, cuerpo: unknown = {}) => {
    const fetchMock = jest.fn(async () => ({ ok, json: async () => cuerpo }));
    global.fetch = fetchMock as unknown as typeof fetch;
    return fetchMock;
  };

  beforeEach(() => {
    document.body.innerHTML = CABECERA;
  });

  afterEach(() => {
    global.fetch = realFetch;
  });

  test('a visitor asks nothing', async () => {
    document.body.innerHTML = '<a href="/acceso/" aria-label="Mi cuenta: entrar o registrarse"></a>';
    const fetchMock = contesta(true);
    await traerRetrato();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  test('without a photo it shows the initials, the first name and the zone', async () => {
    contesta(true, { nombre: 'Carla Villar', foto: null, ubicacion: 'San Luis Potosí' });
    await traerRetrato();
    expect(barra().textContent).toContain('CV');
    expect(barra().querySelector('[data-retrato-corto]')!.textContent).toBe('Carla');
    expect(barra().getAttribute('aria-label')).toBe('Mi cuenta, Carla');
    expect(tarjeta().querySelector('strong')!.textContent).toBe('Carla Villar');
    expect(tarjeta().querySelector('[data-retrato-zona]')!.textContent).toBe('San Luis Potosí');
  });

  test('a name is written as text, never as HTML', () => {
    pintarRetrato({ nombre: '<img src=x> Villar', foto: null, ubicacion: '<b>x</b>' });
    expect(document.querySelectorAll('img, b')).toHaveLength(0);
  });

  test('with no zone the card keeps saying what is inside', () => {
    pintarRetrato({ nombre: 'Carla', foto: null, ubicacion: null });
    expect(tarjeta().textContent).toContain('Tus compras y tus puntos');
  });

  test('when the store does not answer the links stay as Django wrote them', async () => {
    contesta(false);
    await traerRetrato();
    expect(barra().querySelector('svg')).not.toBeNull();
    expect(barra().getAttribute('aria-label')).toBe('Mi cuenta');
  });

  test('who gave no name keeps the icon', () => {
    pintarRetrato({ nombre: '', foto: null, ubicacion: null });
    expect(barra().querySelector('svg')).not.toBeNull();
    expect(barra().textContent).toContain('Mi cuenta');
  });

  test.each([
    ['Carla Villar', 'CV'],
    ['  ángela   de la Rosa ', 'ÁD'],
    ['Ana', 'A'],
    ['', '']
  ])('the initials of «%s» are «%s»', (nombre, letras) => {
    expect(iniciales(nombre)).toBe(letras);
  });
});
