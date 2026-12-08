import { mountFavorite } from './favorites';
/**
 * When the Louis Vuitton search gets its code. Nothing here is React: this file is all the
 * entries load up front. The search is an enhancement of a popover that already works, so it is
 * fetched after the page has loaded and the browser is idle, or the moment the visitor reaches
 * for the magnifier (hover, focus or touch), whichever comes first. It never competes with the
 * first paint, and a failed load leaves the plain search form in place.
 */
export function programarLupaTienda(): void {
  document.querySelectorAll<HTMLButtonElement>('[data-store-favorite]').forEach(mountFavorite);
  const disparador = document.getElementById('searchBtn');
  if (!disparador || !document.querySelector('[data-store-search]')) {
    return;
  }
  /* Whatever closes the popover (Escape, the X, a tap outside), the visitor lands back on the magnifier. */
  const panel = document.querySelector<HTMLElement>('[data-store-search]')!;
  const blocked: HTMLElement[] = [];
  panel.addEventListener('toggle', (evento) => {
    if ((evento as ToggleEvent).newState === 'open') {
      panel.setAttribute('aria-modal', 'true');
      let node: HTMLElement | null = panel;
      while (node && node !== document.body) {
        for (const sibling of Array.from(node.parentElement?.children ?? [])) {
          if (sibling !== node && sibling instanceof HTMLElement && !sibling.inert) {
            sibling.inert = true;
            blocked.push(sibling);
          }
        }
        node = node.parentElement;
      }
    }
    if ((evento as ToggleEvent).newState === 'closed') {
      blocked.splice(0).forEach(element => { element.inert = false; });
      panel.removeAttribute('aria-modal');
      disparador.focus();
    }
  });
  let pedido = false;
  const montar = (): void => {
    if (pedido) {
      return;
    }
    pedido = true;
    for (const evento of ['pointerenter', 'focus', 'touchstart'] as const) {
      disparador.removeEventListener(evento, montar);
    }
    void import('./montar-tienda')
      .then(({ montarLupaTienda }) => montarLupaTienda())
      .catch(() => {
        /* The plain form keeps working. */
      });
  };
  for (const evento of ['pointerenter', 'focus', 'touchstart'] as const) {
    disparador.addEventListener(evento, montar, { passive: true });
  }
  const alReposo = (): void => {
    const idle = (window as unknown as { requestIdleCallback?: (cb: () => void, o?: { timeout: number }) => void }).requestIdleCallback;
    if (idle) {
      idle(montar, { timeout: 4000 });
    } else {
      window.setTimeout(montar, 2000);
    }
  };
  if (document.readyState === 'complete') {
    alReposo();
  } else {
    window.addEventListener('load', alReposo, { once: true });
  }
}
