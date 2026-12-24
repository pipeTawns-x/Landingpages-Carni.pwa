/* The ticket dialog of an order and the detail page: backdrop click, "Cerrar", "Imprimir ticket"
   and the focus back to the button that opened it. Esc is native. Without this script the invoker
   commands (command="show-modal" / "close") still open and close the dialog. External file, so the
   panel's CSP (script-src 'self') admits it. */
(() => {
  let trigger = null;

  document.addEventListener(
    'click',
    (event) => {
      const target = event.target;
      if (!(target instanceof Element)) return;
      const opener = target.closest('[commandfor^="pedido-"][command="show-modal"], [data-ver-ticket]');
      if (opener) trigger = opener;
    },
    true,
  );

  document.addEventListener('click', (event) => {
    const target = event.target;
    if (!(target instanceof Element)) return;
    // The backdrop is part of the dialog element itself: the hoja inside fills the rest.
    if (target instanceof HTMLDialogElement && target.matches('[data-ticket-modal]')) {
      target.close();
      return;
    }
    const closer = target.closest('[data-cerrar]');
    if (closer) {
      const dialog = closer.closest('dialog');
      if (dialog) dialog.close();
      return;
    }
    if (target.closest('[data-print-ticket]')) window.print();
  });

  // `close` does not bubble: listen in the capture phase. Browsers return the focus themselves;
  // this covers the dialogs the board moves into another container and the ones opened from React.
  document.addEventListener(
    'close',
    (event) => {
      const dialog = event.target;
      if (!(dialog instanceof HTMLDialogElement) || !dialog.matches('[data-ticket-modal]')) return;
      if (trigger && trigger.isConnected) trigger.focus();
    },
    true,
  );
})();
