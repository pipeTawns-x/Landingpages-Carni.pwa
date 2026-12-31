import '@testing-library/jest-dom/jest-globals';
import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { api } from '@src/lib/api';
import { wireMiCuenta } from '@src/ui/site-shell';
import { abrirMiCuenta } from '../montar';

// The board loads apart and has its own tests; here only the window around it matters.
jest.mock('@src/components/TableroDeTrabajo/Trabajo', () => ({ Trabajo: () => null }));
jest.mock('@src/lib/api', () => ({ api: { get: jest.fn(), post: jest.fn(), put: jest.fn(), delete: jest.fn() } }));

type Llamada = jest.Mock<(...args: unknown[]) => Promise<unknown>>;
const get = api.get as unknown as Llamada;

const CUENTA = {
  nombre: 'Ana López',
  correo: 'ana@example.com',
  telefono: '*** *** 1234',
  puntos: 120,
  nivel: 'Bronce',
  lugar_del_nivel: 1,
  foto: null,
  ubicacion: 'San Luis Potosí',
  trabaja_en_la_tienda: false
};
const SIN_COMPRAS = { total: 0, siguiente: null, anterior: null, compras: [] };

function responde(cuenta: object = CUENTA): void {
  get.mockImplementation((ruta: unknown) => {
    if (ruta === 'cuenta/') return Promise.resolve({ data: cuenta });
    if (ruta === 'cuenta/compras/') return Promise.resolve({ data: SIN_COMPRAS });
    if (ruta === 'asistente/mensajes/') return Promise.resolve({ data: { mensajes: [] } });
    return Promise.reject(new Error(`unexpected ${String(ruta)}`));
  });
}

function pagina(): HTMLAnchorElement {
  document.body.innerHTML = `
    <button id="menuToggle" type="button">Menú</button>
    <a id="entrada" href="/acceso/" data-mi-cuenta data-whatsapp="https://wa.me/524442715470">Mi cuenta</a>
    <div id="site-menu" popover><a id="delMenu" href="/acceso/" data-mi-cuenta>Club Misericordia</a></div>`;
  return document.getElementById('entrada') as HTMLAnchorElement;
}

const abre = async (origen: HTMLElement) => act(async () => abrirMiCuenta(origen));
const ventana = () => screen.getByRole('dialog', { name: 'Mi cuenta' }) as HTMLDialogElement;
const nombres = () =>
  within(within(ventana()).getByRole('navigation', { name: 'Secciones de tu cuenta' }))
    .getAllByRole('button')
    .map((b) => b.textContent);

beforeEach(() => {
  jest.resetAllMocks();
  responde();
});

afterEach(async () => {
  await act(async () => document.querySelector('dialog')?.close());
  document.body.innerHTML = '';
});

describe('the window of «Mi cuenta»', () => {
  it('opens as a modal dialog over the page, with the focus on its close button', async () => {
    const modal = jest.spyOn(HTMLDialogElement.prototype, 'showModal');
    await abre(pagina());

    expect(modal).toHaveBeenCalledTimes(1);
    expect(ventana()).toHaveAttribute('closedby', 'any');
    expect(screen.getByRole('button', { name: 'Cerrar' })).toHaveFocus();
    expect(await screen.findByText('Ana López')).toBeInTheDocument();
    modal.mockRestore();
  });

  it('does not open twice', async () => {
    const entrada = pagina();
    await abre(entrada);
    await abre(entrada);
    expect(document.querySelectorAll('dialog')).toHaveLength(1);
  });

  it('has four one-word sections, and «Trabajo» only for who works in the store', async () => {
    await abre(pagina());
    await screen.findByText('Ana López');
    expect(nombres()).toEqual(['Compras', 'Puntos', 'Asistente', 'Datos']);

    await act(async () => ventana().close());
    responde({ ...CUENTA, trabaja_en_la_tienda: true });
    await abre(pagina());
    await screen.findByText('Ana López');
    expect(nombres()).toEqual(['Compras', 'Puntos', 'Asistente', 'Datos', 'Trabajo']);
  });

  it('closes with «Cerrar», gives the focus back and stops what was still being asked', async () => {
    let senal: AbortSignal | undefined;
    get.mockImplementation((_ruta: unknown, config: unknown) => {
      senal = (config as { signal?: AbortSignal } | undefined)?.signal;
      return new Promise(() => {});
    });
    const entrada = pagina();
    await abre(entrada);

    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Cerrar' })));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(document.querySelector('dialog')).toBeNull();
    expect(entrada).toHaveFocus();
    expect(senal?.aborted).toBe(true);
  });

  it('closes on a press outside, not on one inside', async () => {
    await abre(pagina());
    const dialogo = ventana();
    dialogo.getBoundingClientRect = () => ({ left: 100, right: 500, top: 100, bottom: 500 }) as DOMRect;

    fireEvent.mouseDown(dialogo, { clientX: 200, clientY: 200 });
    await act(async () => fireEvent.click(dialogo, { clientX: 200, clientY: 200 }));
    expect(dialogo).toHaveAttribute('open');

    fireEvent.mouseDown(dialogo, { clientX: 20, clientY: 20 });
    await act(async () => fireEvent.click(dialogo, { clientX: 20, clientY: 20 }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('closes the menu it was opened from, and returns to its button', async () => {
    pagina();
    const menu = document.getElementById('site-menu') as HTMLElement;
    const cerrarMenu = jest.fn();
    menu.hidePopover = cerrarMenu;
    await abre(document.getElementById('delMenu') as HTMLElement);
    expect(cerrarMenu).toHaveBeenCalled();

    await act(async () => ventana().close());
    expect(document.getElementById('menuToggle')).toHaveFocus();
  });

  it('keeps the chat of the window apart from the one of the page', async () => {
    await abre(pagina());
    document.body.insertAdjacentHTML('beforeend', '<div id="chatMessages"></div>');

    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Asistente' })));

    expect(screen.getByRole('button', { name: 'Asistente' })).toHaveAttribute('aria-current', 'true');
    expect(screen.getByText('¡Hola! Pregúntame por tu última compra, nuestros cortes o una receta.')).toBeInTheDocument();
    expect(document.querySelectorAll('#chatMessages')).toHaveLength(1);
    expect(within(ventana()).getByRole('log')).toBeInTheDocument();
  });
});

describe('the way in from the header', () => {
  it('opens the window instead of leaving the page', async () => {
    const entrada = pagina();
    wireMiCuenta(document);
    const clic = new MouseEvent('click', { bubbles: true, cancelable: true });

    await act(async () => {
      entrada.dispatchEvent(clic);
    });

    expect(clic.defaultPrevented).toBe(true);
    expect(await screen.findByRole('dialog', { name: 'Mi cuenta' })).toBeInTheDocument();
  });

  it('leaves a click with a modifier to the browser', async () => {
    const entrada = pagina();
    wireMiCuenta(document);
    const clic = new MouseEvent('click', { bubbles: true, cancelable: true, metaKey: true });
    // jsdom does not navigate; this only stops its warning.
    document.addEventListener('click', (e) => e.preventDefault(), { once: true });

    await act(async () => {
      entrada.dispatchEvent(clic);
    });

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(get).not.toHaveBeenCalled();
  });

  describe('with «#trabajo» in the address', () => {
    const marco = () => ventana().querySelector('[data-seccion]');
    const llega = async () => {
      window.history.replaceState(null, '', '/#trabajo');
      pagina();
      await act(async () => wireMiCuenta(document));
      await screen.findByText('Ana López');
    };
    afterEach(() => window.history.replaceState(null, '', '/'));

    it('opens the work board, which takes the whole width, and closing cleans the address', async () => {
      responde({ ...CUENTA, trabaja_en_la_tienda: true });
      await llega();
      expect(marco()).toHaveAttribute('data-seccion', 'Trabajo');
      expect(marco()).toHaveAttribute('data-ancho', 'tablero');

      await act(async () => ventana().close());
      expect(window.location.hash).toBe('');
    });

    it('says what failed instead of an empty window, and tries again', async () => {
      get.mockRejectedValue(new Error('sin red'));
      window.history.replaceState(null, '', '/#trabajo');
      pagina();
      await act(async () => wireMiCuenta(document));
      const cuerpo = ventana().querySelector('.mi-cuenta__cuerpo') as HTMLElement;
      expect(await within(cuerpo).findByRole('alert')).toBeInTheDocument();

      responde({ ...CUENTA, trabaja_en_la_tienda: true });
      await act(async () => {
        fireEvent.click(within(cuerpo).getByRole('button', { name: 'Reintentar' }));
      });

      expect(await screen.findByRole('button', { name: 'Trabajo' })).toHaveAttribute('aria-current', 'true');
      expect(within(cuerpo).queryByRole('alert')).not.toBeInTheDocument();
    });

    it('shows the purchases to who does not work in the store', async () => {
      await llega();
      expect(marco()).toHaveAttribute('data-seccion', 'Compras');
      expect(marco()).not.toHaveAttribute('data-ancho');
    });
  });
});
