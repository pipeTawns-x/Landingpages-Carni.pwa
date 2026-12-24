/**
 * The ticket dialog of an order (backend/templates/panel/parciales/pedido_modal.html): a click on
 * its backdrop closes it, "Cerrar" closes it, "Imprimir ticket" prints it (ticket.css prints only
 * the ticket) and, when it closes, the focus goes back to the button that opened it. Esc is native.
 * One listener on the document serves every dialog, including the ones the board moves around.
 * Returns the function that removes the listeners.
 */
export function instalarTicket(doc: Document): () => void {
  let disparador: HTMLElement | null = null;

  const alAbrir = (evento: Event) => {
    const destino = evento.target;
    if (!(destino instanceof Element)) return;
    const boton = destino.closest<HTMLElement>('[commandfor^="pedido-"][command="show-modal"], [data-ver-ticket]');
    if (boton) disparador = boton;
  };

  // A history row links to the detail page (works with no script); with script it opens the
  // same ticket dialog the board's card opens, when the page has one for that order.
  const alVerTicket = (evento: Event) => {
    const destino = evento.target;
    if (!(destino instanceof Element) || !(evento instanceof MouseEvent)) return;
    const enlace = destino.closest<HTMLAnchorElement>('a[data-ver-ticket]');
    const pedido = enlace?.dataset.verTicket;
    if (!enlace || !pedido) return;
    if (evento.button !== 0 || evento.metaKey || evento.ctrlKey || evento.shiftKey || evento.altKey) return;
    const dialogo = doc.getElementById(`pedido-${pedido}`);
    if (!(dialogo instanceof HTMLDialogElement) || !dialogo.matches('[data-ticket-modal]')) return;
    evento.preventDefault();
    dialogo.showModal();
  };

  const alHacerClic = (evento: Event) => {
    const destino = evento.target;
    if (!(destino instanceof Element)) return;
    // The backdrop is part of the dialog element: the sheet inside fills the rest of it.
    if (destino instanceof HTMLDialogElement && destino.matches('[data-ticket-modal]')) {
      destino.close();
      return;
    }
    const cerrar = destino.closest('[data-cerrar]');
    if (cerrar) {
      cerrar.closest('dialog')?.close();
      return;
    }
    if (destino.closest('[data-print-ticket]')) window.print();
  };

  const alCerrar = (evento: Event) => {
    const dialogo = evento.target;
    if (!(dialogo instanceof HTMLDialogElement) || !dialogo.matches('[data-ticket-modal]')) return;
    if (disparador?.isConnected) disparador.focus();
  };

  // `close` does not bubble, so it is heard in the capture phase.
  doc.addEventListener('click', alAbrir, true);
  doc.addEventListener('click', alVerTicket);
  doc.addEventListener('click', alHacerClic);
  doc.addEventListener('close', alCerrar, true);
  return () => {
    doc.removeEventListener('click', alAbrir, true);
    doc.removeEventListener('click', alVerTicket);
    doc.removeEventListener('click', alHacerClic);
    doc.removeEventListener('close', alCerrar, true);
  };
}
