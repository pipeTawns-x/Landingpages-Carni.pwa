import { flushSync } from 'react-dom';
import { createRoot } from 'react-dom/client';
import '../../css/components/mi-cuenta.css';
import { MiCuenta, type Seccion } from './MiCuenta';

let abierta: HTMLDialogElement | null = null;

/**
 * Open «Mi cuenta» over the page. A native modal dialog: the page behind is inert, the focus stays
 * inside and Escape closes it. `origen` is the link that was pressed, and gets the focus back.
 * `seccion` is where it opens; the address keeps no trace of it once the window closes.
 */
export function abrirMiCuenta(origen: HTMLElement, documento: Document = document, seccion?: Seccion): void {
  if (abierta) return;
  // From the menu, the menu closes and the focus returns to its button.
  const menu = origen.closest<HTMLElement>('[popover]');
  menu?.hidePopover?.();
  const volver = menu ? documento.getElementById('menuToggle') : origen;

  const dialogo = documento.createElement('dialog');
  dialogo.className = 'mi-cuenta';
  dialogo.setAttribute('closedby', 'any');
  dialogo.setAttribute('aria-labelledby', 'mi-cuenta-titulo');
  documento.body.append(dialogo);
  abierta = dialogo;

  const raiz = createRoot(dialogo);
  dialogo.addEventListener('close', () => {
    abierta = null;
    // Unmounting stops what each section was still asking for.
    raiz.unmount();
    dialogo.remove();
    if (seccion && window.location.hash) {
      window.history.replaceState(window.history.state, '', window.location.pathname + window.location.search);
    }
    volver?.focus();
  });
  if (!('closedBy' in HTMLDialogElement.prototype)) cerrarAlTocarAfuera(dialogo);
  // Escape here is for the window only, not for the chat drawer behind it.
  dialogo.addEventListener('keydown', (evento) => {
    if (evento.key === 'Escape') evento.stopPropagation();
  });

  flushSync(() =>
    raiz.render(<MiCuenta whatsapp={origen.dataset.whatsapp} inicial={seccion} cerrar={() => dialogo.close()} />)
  );
  dialogo.showModal();
  dialogo.querySelector<HTMLButtonElement>('[data-cerrar]')?.focus();
}

/** `closedby="any"` for the browsers that do not have it yet: a press and release on the backdrop. */
function cerrarAlTocarAfuera(dialogo: HTMLDialogElement): void {
  const fuera = (e: MouseEvent): boolean => {
    const r = dialogo.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  };
  let empezoFuera = false;
  dialogo.addEventListener('mousedown', (e) => {
    empezoFuera = e.target === dialogo && fuera(e);
  });
  dialogo.addEventListener('click', (e) => {
    if (empezoFuera && e.target === dialogo && fuera(e)) dialogo.close();
  });
}
