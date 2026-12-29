import { createRoot } from 'react-dom/client';
import { Asistente } from './Asistente';

/**
 * Wire the floating chat that Django painted (ventas/parciales/_chat.html): open and close the
 * drawer, and put the conversation in it the first time it is opened, so a visit that never uses
 * the chat asks the server nothing.
 */
export function montarChat(documento: Document = document): void {
  const widget = documento.querySelector<HTMLElement>('[data-carni-chat]');
  const cuerpo = widget?.querySelector<HTMLElement>('[data-chat-cuerpo]');
  const boton = widget?.querySelector<HTMLButtonElement>('#chatToggle');
  if (!widget || !cuerpo || !boton) return;
  const panel = widget.querySelector('#chatPanel');
  let montado = false;

  const poner = (abierto: boolean): void => {
    widget.classList.toggle('chat-widget--open', abierto);
    boton.setAttribute('aria-expanded', String(abierto));
    boton.setAttribute('aria-label', abierto ? 'Cerrar asistente virtual' : 'Abrir asistente virtual');
    panel?.setAttribute('aria-hidden', String(!abierto));
    if (!abierto) {
      // The focus does not stay inside a drawer nobody sees.
      if (panel?.contains(documento.activeElement)) boton.focus();
      return;
    }
    if (!montado) {
      montado = true;
      createRoot(cuerpo).render(<Asistente lugar="tienda" whatsapp={widget.dataset.whatsapp} />);
    }
    // After the drawer has slid in.
    window.setTimeout(() => cuerpo.querySelector<HTMLInputElement>('#chatInput')?.focus(), 250);
  };

  boton.addEventListener('click', () => poner(!widget.classList.contains('chat-widget--open')));
  widget.querySelector('#chatClose')?.addEventListener('click', () => poner(false));
  documento.addEventListener('keydown', (evento) => {
    if (evento.key === 'Escape' && widget.classList.contains('chat-widget--open')) poner(false);
  });
}
