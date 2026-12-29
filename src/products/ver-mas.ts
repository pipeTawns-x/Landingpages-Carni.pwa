/**
 * The catalogue a tray at a time (backend/ventas/templates/ventas/parciales/_catalogo.html).
 *
 * Django paints the first tray and a plain link to the next one, so the list works without script.
 * Here the next trays arrive by scrolling: the same cards, painted by /api/v1/productos/. What was
 * loaded stays in the history entry, so coming back from a sheet finds the list as it was left.
 */

const TOO_FAST = 'Vas muy rápido. Espera un minuto e intenta otra vez.';
const FAILED = 'No pudimos cargar más productos.';

/** What the history entry of the list remembers. */
type Left = { cards: string; href: string | null; from: string | null; y: number };

async function fetchPage(url: string): Promise<string> {
  const response = await fetch(url, { credentials: 'same-origin', headers: { Accept: 'text/html' } });
  if (!response.ok) throw new Error(String(response.status));
  return response.text();
}

function reloaded(): boolean {
  const entry = performance.getEntriesByType?.('navigation')[0] as PerformanceNavigationTiming | undefined;
  return entry?.type === 'reload';
}

export function wireMoreProducts(root = document, read = fetchPage): void {
  const grid = root.querySelector<HTMLElement>('[data-product-grid]');
  const link = root.querySelector<HTMLAnchorElement>('[data-more-products]');
  const status = root.querySelector<HTMLElement>('[data-product-status]');
  if (!grid || !link || !status || link.dataset.enhanced) return;
  link.dataset.enhanced = 'true';

  const ids = () => Array.from(grid.children, node => node.getAttribute('data-product-id'));
  // A page opened in the middle of the list already has some products behind it.
  const behind = Number(grid.dataset.seen ?? grid.children.length) - grid.children.length;
  let seen = new Set(ids());
  let busy = false;
  let observer: IntersectionObserver | undefined;
  let retry: HTMLButtonElement | undefined;

  const count = () => {
    const total = grid.dataset.total;
    status.textContent = total
      ? `${behind + seen.size} de ${total} producto${total === '1' ? '' : 's'}.`
      : `${seen.size} productos.`;
  };

  const remember = () => {
    const left: Left = {
      cards: grid.innerHTML,
      href: link.isConnected ? link.getAttribute('href') : null,
      from: link.dataset.moreFrom ?? null,
      y: window.scrollY,
    };
    try {
      history.replaceState({ ...history.state, catalogo: left }, '');
    } catch {
      // The browser refuses one that is too big or comes too often: the list goes on, not remembered.
    }
  };

  const finish = () => {
    observer?.disconnect();
    link.remove();
  };

  const append = (incoming: Element): HTMLAnchorElement | null => {
    const batch = root.createDocumentFragment();
    let first: HTMLAnchorElement | null = null;
    for (const card of Array.from(incoming.children)) {
      const id = card.getAttribute('data-product-id');
      if (!id || seen.has(id)) continue;
      seen.add(id);
      const copy = root.importNode(card, true);
      copy.classList.add('producto-card--llega');
      first ??= copy.querySelector<HTMLAnchorElement>('a[href]');
      batch.append(copy);
    }
    grid.append(batch);
    return first;
  };

  const loadTray = async (manual: boolean) => {
    if (busy) return;
    busy = true;
    retry?.remove();
    link.setAttribute('aria-disabled', 'true');
    status.setAttribute('data-loading', '');
    status.textContent = 'Cargando productos…';
    try {
      const source = link.dataset.moreFrom ?? link.href;
      const tray = new DOMParser().parseFromString(await read(source), 'text/html');
      const incoming = tray.querySelector('[data-product-grid]');
      if (!incoming) throw new Error('Missing catalogue');
      const first = append(incoming);
      const next = tray.querySelector<HTMLAnchorElement>('[data-more-products]');
      if (next) {
        link.setAttribute('href', next.getAttribute('href') ?? '');
        if (next.dataset.moreFrom) link.dataset.moreFrom = next.dataset.moreFrom;
        // Observing again asks again when the link is still on screen.
        observer?.disconnect();
        observer?.observe(link);
      } else finish();
      if (manual) first?.focus({ preventScroll: true });
      count();
      remember();
    } catch (error) {
      observer?.disconnect();
      status.textContent = error instanceof Error && error.message === '429' ? TOO_FAST : FAILED;
      retry = root.createElement('button');
      retry.type = 'button';
      retry.className = 'productos-reintentar';
      retry.setAttribute('data-product-retry', '');
      retry.textContent = 'Intentar otra vez';
      retry.addEventListener('click', () => void loadTray(true));
      status.after(retry);
    } finally {
      busy = false;
      status.removeAttribute('data-loading');
      link.removeAttribute('aria-disabled');
    }
  };

  link.addEventListener('click', event => {
    if (event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    void loadTray(true);
  });
  if ('IntersectionObserver' in window) {
    observer = new IntersectionObserver(
      entries => {
        if (entries.some(entry => entry.isIntersecting)) void loadTray(false);
      },
      { rootMargin: '0px 0px 240px' },
    );
  }

  const left = (history.state as { catalogo?: Left } | null)?.catalogo;
  if (left && !reloaded()) {
    // Our own cards, as this page serialized them before the person left.
    grid.innerHTML = left.cards;
    grid.querySelectorAll('.producto-card--llega').forEach(card => card.classList.remove('producto-card--llega'));
    seen = new Set(ids());
    if (left.href) {
      link.setAttribute('href', left.href);
      if (left.from) link.dataset.moreFrom = left.from;
    } else finish();
    count();
    window.scrollTo(0, left.y);
  }

  if (link.isConnected) observer?.observe(link);
  grid.addEventListener('click', remember);
  window.addEventListener('pagehide', remember);
}
