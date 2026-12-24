import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';
import { instalarTicket } from '../ticket';

/**
 * The ticket dialog of an order: a click on its backdrop closes it, "Cerrar" closes it, "Imprimir
 * ticket" prints, and when it closes the focus goes back to the button that opened it. jsdom has
 * no showModal, so the dialog's close is a spy and the tests drive the events the browser fires.
 */
describe('ticket del pedido', () => {
  let quitar: () => void;
  let dialogo: HTMLDialogElement;
  let abrir: HTMLButtonElement;
  let cerrar: jest.Mock;

  beforeEach(() => {
    document.body.innerHTML = `
      <button type="button" data-ver-ticket id="abrir">Ver ticket</button>
      <dialog id="pedido-1" data-ticket-modal="1" open>
        <div class="ticket-hoja">
          <p id="dentro">Pedido #1</p>
          <button type="button" data-print-ticket>Imprimir ticket</button>
          <button type="button" data-cerrar>Cerrar</button>
        </div>
      </dialog>`;
    dialogo = document.getElementById('pedido-1') as HTMLDialogElement;
    abrir = document.getElementById('abrir') as HTMLButtonElement;
    cerrar = jest.fn();
    dialogo.close = cerrar as unknown as () => void;
    quitar = instalarTicket(document);
  });

  afterEach(() => quitar());

  it('closes on a click on the backdrop (the dialog element itself)', () => {
    dialogo.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    expect(cerrar).toHaveBeenCalledTimes(1);
  });

  it('does not close on a click inside the ticket', () => {
    document.getElementById('dentro')!.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    expect(cerrar).not.toHaveBeenCalled();
  });

  it('closes with the Cerrar button', () => {
    (dialogo.querySelector('[data-cerrar]') as HTMLElement).click();
    expect(cerrar).toHaveBeenCalledTimes(1);
  });

  it('prints with Imprimir ticket', () => {
    const imprimir = jest.fn();
    window.print = imprimir;
    (dialogo.querySelector('[data-print-ticket]') as HTMLElement).click();
    expect(imprimir).toHaveBeenCalledTimes(1);
  });

  it('returns the focus to the button that opened it when the dialog closes', () => {
    // A click does not always focus a button (Safari), so the focus is on nothing when it closes.
    abrir.click();
    expect(document.activeElement).toBe(document.body);
    dialogo.dispatchEvent(new Event('close'));
    expect(document.activeElement).toBe(abrir);
  });

  describe('history links (data-ver-ticket="<pk>")', () => {
    let enlace: HTMLAnchorElement;
    let mostrar: jest.Mock;

    beforeEach(() => {
      document.body.insertAdjacentHTML(
        'beforeend',
        '<a id="fila" href="/panel/pedidos/1/" data-ver-ticket="1">#1</a>' +
          '<a id="sin-modal" href="/panel/pedidos/9/" data-ver-ticket="9">#9</a>',
      );
      enlace = document.getElementById('fila') as HTMLAnchorElement;
      mostrar = jest.fn();
      dialogo.showModal = mostrar as unknown as () => void;
    });

    it('opens the ticket dialog of that order instead of following the link', () => {
      const evento = new MouseEvent('click', { bubbles: true, cancelable: true });
      enlace.dispatchEvent(evento);
      expect(mostrar).toHaveBeenCalledTimes(1);
      expect(evento.defaultPrevented).toBe(true);
    });

    it('lets the link work when the page has no dialog for that order', () => {
      const evento = new MouseEvent('click', { bubbles: true, cancelable: true });
      document.getElementById('sin-modal')!.dispatchEvent(evento);
      expect(mostrar).not.toHaveBeenCalled();
      expect(evento.defaultPrevented).toBe(false);
    });

    it('keeps the normal click of the browser for a modified click (new tab)', () => {
      const evento = new MouseEvent('click', { bubbles: true, cancelable: true, ctrlKey: true });
      enlace.dispatchEvent(evento);
      expect(mostrar).not.toHaveBeenCalled();
      expect(evento.defaultPrevented).toBe(false);
    });
  });

  it('stops listening once removed', () => {
    quitar();
    dialogo.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    expect(cerrar).not.toHaveBeenCalled();
  });
});
