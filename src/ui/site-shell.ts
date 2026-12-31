/**
 * The behaviour of the one header of the public pages (ventas/parciales/_cabecera.html and
 * _buscar.html). The header already works without this: the menu, the search and the contact
 * panel are native popovers opened by `popovertarget`, and the search is a GET form. This adds:
 * - the bar: transparent at the top (over the film on the landing), black once the page scrolls,
 *   with the wordmark shrunk (classes only; the CSS animates transform and opacity);
 * - the live suggestions of the search, from ventas:buscar, written with textContent only;
 * - links inside a panel that point to this same page close the panel, so the section they
 *   scroll to is not hidden behind it;
 * - with an account open, the account link opens «Mi cuenta» over the page (src/cuenta, loaded at
 *   the first click); without one, or without this, it goes to /acceso/. The link shows the photo
 *   and the first name of the person (retrato.ts), and `#trabajo` in the address opens the work board.
 * No inline style and no inline handler: CSP 'self'.
 */

import { activarMenuAnimado } from '../components/MenuAnimado/activar';
import { traerRetrato } from './retrato';

const SCROLL_SOLID = 8;
const SEARCH_MIN_LENGTH = 2;
const SEARCH_DELAY_MS = 180;

interface SearchResult {
  nombre: string;
  url: string;
  precio: string;
  unidad: string;
  imagen: string | null;
}

/** Transparent to black, and the wordmark shrinks, as soon as the page leaves the top. */
export function governSiteHeader(root: Document = document): () => void {
  const header = root.querySelector<HTMLElement>('[data-site-header]');
  if (!header) {
    return () => {};
  }
  const hero = root.querySelector<HTMLElement>('.home-hero-video');
  const bar = (): number => header.getBoundingClientRect().height || 56;

  let queued = false;
  const update = (): void => {
    queued = false;
    const scrolled = window.scrollY > SCROLL_SOLID;
    const solid = hero ? hero.getBoundingClientRect().bottom <= bar() : scrolled;
    header.classList.toggle('is-solid', solid);
    header.classList.toggle('main-header--solid', solid);
    header.classList.toggle('is-compact', scrolled);
  };
  const queue = (): void => {
    if (!queued) {
      queued = true;
      window.requestAnimationFrame(update);
    }
  };

  window.addEventListener('scroll', queue, { passive: true });
  window.addEventListener('resize', queue, { passive: true });
  update();
  return () => {
    window.removeEventListener('scroll', queue);
    window.removeEventListener('resize', queue);
  };
}

/** A link to an anchor of this same page closes the popover it lives in. */
export function closePanelsOnSamePageLinks(root: Document = document): void {
  root.querySelectorAll<HTMLAnchorElement>('[popover] a[href*="#"]').forEach((link) => {
    link.addEventListener('click', () => {
      const target = new URL(link.href, window.location.href);
      if (target.pathname !== window.location.pathname) {
        return;
      }
      const panel = link.closest<HTMLElement>('[popover]');
      if (panel && typeof panel.hidePopover === 'function' && panel.matches(':popover-open')) {
        panel.hidePopover();
      }
    });
  });
}

function renderResults(list: HTMLElement, results: SearchResult[]): void {
  list.replaceChildren(
    ...results.map((result) => {
      const item = document.createElement('li');
      const link = document.createElement('a');
      link.className = 'site-search__result';
      link.href = result.url;
      if (result.imagen) {
        const image = document.createElement('img');
        image.src = result.imagen;
        image.alt = '';
        image.width = 56;
        image.height = 56;
        image.loading = 'lazy';
        image.decoding = 'async';
        link.append(image);
      }
      const name = document.createElement('span');
      name.className = 'site-search__name';
      name.textContent = result.nombre;
      const price = document.createElement('span');
      price.className = 'site-search__price';
      price.textContent = `$${result.precio} / ${result.unidad}`;
      link.append(name, price);
      item.append(link);
      return item;
    })
  );
}

/** The suggestions under the field: real active products, from the store's own endpoint. */
export function wireSearchSuggestions(root: Document = document): void {
  const panel = root.querySelector<HTMLElement>('[data-search-endpoint]');
  const input = panel?.querySelector<HTMLInputElement>('input[name="q"]');
  const list = panel?.querySelector<HTMLElement>('[data-search-results]');
  const status = panel?.querySelector<HTMLElement>('[data-search-status]');
  if (!panel || !input || !list || !status) {
    return;
  }
  const endpoint = panel.dataset.searchEndpoint ?? '';
  let timer = 0;
  let controller: AbortController | null = null;

  const ask = async (query: string): Promise<void> => {
    controller?.abort();
    controller = new AbortController();
    const url = new URL(endpoint, window.location.href);
    url.searchParams.set('q', query);
    try {
      const response = await fetch(url, {
        headers: { Accept: 'application/json' },
        credentials: 'same-origin',
        signal: controller.signal
      });
      const body = (await response.json()) as { resultados?: SearchResult[]; error?: string };
      const results = body.resultados ?? [];
      renderResults(list, results);
      if (body.error) {
        status.textContent = body.error;
      } else if (results.length === 0) {
        status.textContent = `Sin resultados para «${query}». Prueba con otro corte.`;
      } else {
        status.textContent = `${results.length} ${results.length === 1 ? 'sugerencia' : 'sugerencias'}.`;
      }
    } catch (error) {
      if ((error as Error).name !== 'AbortError') {
        status.textContent = 'No pudimos buscar ahora. Pulsa Buscar para ver el catálogo.';
      }
    }
  };

  input.addEventListener('input', () => {
    window.clearTimeout(timer);
    const query = input.value.trim();
    if (query.length < SEARCH_MIN_LENGTH) {
      controller?.abort();
      list.replaceChildren();
      status.textContent = 'Escribe al menos dos letras para ver sugerencias.';
      return;
    }
    timer = window.setTimeout(() => void ask(query), SEARCH_DELAY_MS);
  });

  panel.addEventListener('toggle', (event) => {
    if ((event as ToggleEvent).newState === 'open') {
      input.focus();
      input.select();
    }
  });
}

const TRABAJO = '#trabajo';

function abrirVentana(link: HTMLAnchorElement, root: Document, seccion?: 'Trabajo'): void {
  import('../cuenta/montar')
    .then(({ abrirMiCuenta }) => abrirMiCuenta(link, root, seccion))
    .catch(() => window.location.assign(link.href));
}

/** The account link Django marked with `data-mi-cuenta` opens the window instead of leaving. */
export function wireMiCuenta(root: Document = document): void {
  const links = root.querySelectorAll<HTMLAnchorElement>('a[data-mi-cuenta]');
  links.forEach((link) => {
    link.addEventListener('click', (event) => {
      // A new tab or window is still a new tab or window.
      if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
        return;
      }
      event.preventDefault();
      abrirVentana(link, root);
    });
  });
  if (!links.length) {
    return;
  }
  // Who works in the store keeps `…/#trabajo` as a bookmark, or arrives from a message.
  const porDireccion = (): void => {
    if (window.location.hash === TRABAJO) abrirVentana(links[0], root, 'Trabajo');
  };
  window.addEventListener('hashchange', porDireccion);
  porDireccion();
}

export function initSiteShell(root: Document = document): void {
  activarMenuAnimado(root);
  governSiteHeader(root);
  closePanelsOnSamePageLinks(root);
  wireSearchSuggestions(root);
  wireMiCuenta(root);
  void traerRetrato(root);
}
