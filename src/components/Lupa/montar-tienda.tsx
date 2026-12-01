import { createRoot } from 'react-dom/client';
import { LupaTienda } from './LupaTienda';

/**
 * Fills the search popover of the Django pages (`parciales/_buscar.html`, the element marked
 * `data-store-search`) with the Louis Vuitton search. The popover, the `#searchBtn` that opens it,
 * Escape and the tap outside are the browser's; the markup that was there (a GET form) stays as
 * the fallback until this replaces it, and replaces it with the same form, enhanced.
 */
export function montarLupaTienda(): void {
  const panel = document.querySelector<HTMLElement>('[data-store-search]');
  if (!panel || panel.dataset.lupa === 'lista') {
    return;
  }
  panel.dataset.lupa = 'lista';

  const formulario = panel.querySelector<HTMLFormElement>('form');
  const campo = panel.querySelector<HTMLInputElement>('input[name="q"]');
  const accion = formulario?.getAttribute('action') ?? '/productos/';
  const endpoint = panel.dataset.searchEndpoint ?? '';
  const abierto = panel.matches(':popover-open');
  const inicial = campo?.value ?? '';

  const cerrar = (): void => {
    if (panel.matches(':popover-open')) {
      panel.hidePopover();
    }
  };

  const anfitrion = document.createElement('div');
  anfitrion.className = 'site-search__host';
  panel.replaceChildren(anfitrion);
  createRoot(anfitrion).render(<LupaTienda accion={accion} alCerrar={cerrar} endpoint={endpoint} inicial={inicial} />);

  const enfocar = (): void => {
    const nuevo = panel.querySelector<HTMLInputElement>('input[name="q"]');
    nuevo?.focus();
    nuevo?.select();
  };
  panel.addEventListener('toggle', (evento) => {
    if ((evento as ToggleEvent).newState === 'open') {
      enfocar();
    }
  });
  if (abierto) {
    window.requestAnimationFrame(enfocar);
  }
}
