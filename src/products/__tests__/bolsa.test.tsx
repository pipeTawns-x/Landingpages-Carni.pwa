/**
 * The cart drawer of the Django products page (backend/ventas/templates/ventas/parciales/
 * _bolsa.html): a native modal <dialog>, opened by the header's cart link. The browser provides
 * the inert page, the focus containment and Escape, so these tests only pin what the script adds:
 * the link opens the drawer instead of navigating, a modified click still navigates, the hash
 * #bolsa opens it on arrival, the focus never gets lost on close, and the light dismiss works
 * where the browser has no `closedby`.
 */
import { afterEach, beforeEach, describe, expect, test } from '@jest/globals';
import { dibujar, dibujarLinea, paso, pesos, siguiente, wireBolsa, type BolsaLinea } from '../bolsa';

const PAGE = `
  <a href="/carrito/" id="cartBtn" aria-controls="bolsa" aria-label="Carrito">Carrito</a>
  <dialog id="bolsa" aria-labelledby="bolsa-titulo" closedby="any">
    <div class="bolsa__panel" data-panel>
      <h2 id="bolsa-titulo">Tu pedido</h2>
      <form method="dialog"><button type="submit" autofocus aria-label="Cerrar el pedido">x</button></form>
    </div>
  </dialog>`;

const trigger = (): HTMLAnchorElement => document.getElementById('cartBtn') as HTMLAnchorElement;
const drawer = (): HTMLDialogElement => document.getElementById('bolsa') as HTMLDialogElement;

function click(init: MouseEventInit = {}): MouseEvent {
  const event = new MouseEvent('click', { bubbles: true, cancelable: true, ...init });
  trigger().dispatchEvent(event);
  return event;
}

describe('wireBolsa', () => {
  beforeEach(() => {
    document.body.innerHTML = PAGE;
    window.location.hash = '';
  });
  afterEach(() => {
    document.body.innerHTML = '';
  });

  test('a click on the cart link opens the drawer instead of leaving the page', () => {
    wireBolsa();
    const event = click();

    expect(event.defaultPrevented).toBe(true);
    expect(drawer().open).toBe(true);
    expect(trigger().getAttribute('aria-expanded')).toBe('true');
  });

  test('a click with a modifier key still follows the link, as a link should', () => {
    wireBolsa();

    for (const init of [{ ctrlKey: true }, { metaKey: true }, { shiftKey: true }, { button: 1 }]) {
      const event = click(init);
      expect(event.defaultPrevented).toBe(false);
    }
    expect(drawer().open).toBe(false);
  });

  test('closing the drawer tells the button it is collapsed again', () => {
    wireBolsa();
    click();

    drawer().close();

    expect(trigger().getAttribute('aria-expanded')).toBe('false');
  });

  test('when nothing holds the focus after closing, it goes back to the cart button', () => {
    wireBolsa();
    click();
    (document.activeElement as HTMLElement | null)?.blur();

    drawer().close();

    return Promise.resolve().then(() => expect(document.activeElement).toBe(trigger()));
  });

  test('arriving at #bolsa never opens the drawer without an explicit action', () => {
    window.location.hash = '#bolsa';
    wireBolsa();

    expect(drawer().open).toBe(false);
  });

  test('without #bolsa the drawer stays closed on arrival', () => {
    wireBolsa();

    expect(drawer().open).toBe(false);
  });

  test('where the browser has no showModal the link keeps working as a plain link', () => {
    const original = HTMLDialogElement.prototype.showModal;
    // @ts-expect-error the point of the test is a browser without the method
    HTMLDialogElement.prototype.showModal = undefined;
    try {
      wireBolsa();
      const event = click();

      expect(event.defaultPrevented).toBe(false);
    } finally {
      HTMLDialogElement.prototype.showModal = original;
    }
  });

  test('where closedby is missing, a press and a release outside the panel close the drawer', () => {
    // jsdom has no closedBy: this is the fallback of the guidance.
    wireBolsa();
    click();
    const panel = document.querySelector('[data-panel]') as HTMLElement;
    panel.getBoundingClientRect = () => ({ left: 100, right: 300, top: 100, bottom: 300 }) as DOMRect;
    drawer().getBoundingClientRect = panel.getBoundingClientRect;

    drawer().dispatchEvent(new MouseEvent('pointerdown', { clientX: 10, clientY: 10, bubbles: true }));
    drawer().dispatchEvent(new MouseEvent('pointerup', { clientX: 10, clientY: 10, bubbles: true }));

    expect(drawer().open).toBe(false);
  });

  test('a press inside the panel does not close the drawer', () => {
    wireBolsa();
    click();
    drawer().getBoundingClientRect = () => ({ left: 0, right: 400, top: 0, bottom: 400 }) as DOMRect;

    drawer().dispatchEvent(new MouseEvent('pointerdown', { clientX: 200, clientY: 200, bubbles: true }));
    drawer().dispatchEvent(new MouseEvent('pointerup', { clientX: 200, clientY: 200, bubbles: true }));

    expect(drawer().open).toBe(true);
  });

  test('a page without the drawer is left alone', () => {
    document.body.innerHTML = '<a href="/carrito/" id="cartBtn">Carrito</a>';

    expect(() => wireBolsa()).not.toThrow();
    expect(click().defaultPrevented).toBe(false);
  });
  test('a photo that fails to load hides itself and shows the tile with the initial', () => {
    document.body.innerHTML = PAGE.replace(
      '</div>\n  </dialog>',
      '<div class="bolsa__foto" id="foto"><img src="/missing.webp" alt="" width="72" height="72"><span class="bolsa__inicial" aria-hidden="true" hidden>B</span></div></div>\n  </dialog>'
    );
    const photo = document.querySelector('#foto') as HTMLElement;
    const image = photo.querySelector('img') as HTMLImageElement;
    const tile = photo.querySelector('.bolsa__inicial') as HTMLElement;
    wireBolsa();

    image.dispatchEvent(new Event('error'));

    expect(image.hidden).toBe(true);
    expect(tile.hidden).toBe(false);
  });

  test('a photo that already failed before the drawer was wired is caught when the drawer opens', () => {
    document.body.innerHTML = PAGE.replace(
      '</div>\n  </dialog>',
      '<div class="bolsa__foto"><img src="/missing.webp" alt="" width="72" height="72"><span class="bolsa__inicial" aria-hidden="true" hidden>M</span></div></div>\n  </dialog>'
    );
    const image = document.querySelector('.bolsa__foto img') as HTMLImageElement;
    Object.defineProperty(image, 'complete', { value: true });
    Object.defineProperty(image, 'naturalWidth', { value: 0 });
    wireBolsa();

    click();

    expect(image.hidden).toBe(true);
    expect((document.querySelector('.bolsa__inicial') as HTMLElement).hidden).toBe(false);
  });
});

const LINEA: BolsaLinea = {
  producto_id: 7,
  nombre: 'Bistec',
  url: '/productos/7/',
  imagen: '/img/bistec.webp',
  cantidad: '2 kg',
  nota: 'Sin grasa',
  precio: '400.00',
  modo: 'weight',
  monto: '2',
  unidad: 'kg',
  actualizar: '/carrito/actualizar/7/',
  quitar: '/carrito/quitar/7/',
};

describe('the drawer draws what the server quotes', () => {
  test('money is only formatted, never calculated: the text of the server comes out as pesos', () => {
    expect(pesos('400.00')).toMatch(/400\.00/);
    expect(pesos(null)).toBeNull();
    expect(pesos('abc')).toBeNull();
  });

  test('a line shows photo, name, how it was asked, the line total, a stepper and a remove button', () => {
    const item = dibujarLinea(LINEA);

    expect(item.querySelector('img')?.getAttribute('src')).toBe('/img/bistec.webp');
    expect(item.querySelector('.bolsa__nombre')?.textContent).toBe('Bistec');
    expect(item.querySelector('.bolsa__cantidad')?.textContent).toBe('2 kg');
    expect(item.querySelector('[data-precio]')?.textContent).toMatch(/400\.00/);
    expect(item.querySelectorAll('[data-paso]')).toHaveLength(2);
    expect(item.querySelector('[data-quitar]')?.getAttribute('aria-label')).toBe('Quitar Bistec del pedido');
  });

  test('without a price the line says the store calculates it, and the data is never parsed as HTML', () => {
    const item = dibujarLinea({ ...LINEA, precio: null, nombre: '<b>Bistec</b>' });

    expect(item.querySelector('[data-precio]')?.textContent).toBe('Lo calcula la carnicería');
    expect(item.querySelector('b')).toBeNull();
  });

  test('the steps follow how the line was asked, and the amount never goes to zero or float noise', () => {
    expect(paso(LINEA)).toBe(0.5);
    expect(paso({ ...LINEA, unidad: 'g' })).toBe(250);
    expect(paso({ ...LINEA, modo: 'money' })).toBe(50);
    expect(paso({ ...LINEA, modo: 'pieces' })).toBe(1);
    expect(siguiente({ ...LINEA, monto: '0.1' }, 1)).toBe('0.6');
    expect(siguiente({ ...LINEA, monto: '0.5' }, -1)).toBeNull();
  });

  test('painting the cart sets the total, the counts and swaps the footer for the empty state', () => {
    document.body.innerHTML = `<span data-cart-count>1</span><dialog id="bolsa">
      <p data-bolsa-cuenta></p><div class="bolsa__cuerpo"><ul data-bolsa-lineas></ul><div data-bolsa-vacio hidden></div></div>
      <dd data-bolsa-pedido></dd><dd data-bolsa-total></dd>
      <div data-bolsa-con></div><div data-bolsa-sin hidden></div></dialog>`;
    const dialog = document.getElementById('bolsa') as HTMLDialogElement;
    const map = new Map<string, BolsaLinea>();

    dibujar(dialog, { total_lineas: 1, total: '400.00', lineas: [LINEA] }, map);
    expect(dialog.querySelector('[data-bolsa-total]')?.textContent).toMatch(/400\.00/);
    expect(dialog.querySelector('[data-bolsa-cuenta]')?.textContent).toBe('1 producto');
    expect(map.get('7')).toBe(LINEA);

    dibujar(dialog, { total_lineas: 0, total: null, lineas: [] }, map);
    expect((dialog.querySelector('[data-bolsa-vacio]') as HTMLElement).hidden).toBe(false);
    expect((dialog.querySelector('[data-bolsa-con]') as HTMLElement).hidden).toBe(true);
    expect((dialog.querySelector('[data-bolsa-sin]') as HTMLElement).hidden).toBe(false);
    expect(dialog.querySelector('[data-bolsa-cuenta]')?.textContent).toBe('Sin productos');
    expect((document.querySelector('[data-cart-count]') as HTMLElement).hidden).toBe(true);
  });
});
