async function fetchPage(url: string): Promise<string> {
  const response = await fetch(url, { credentials: 'same-origin', headers: { Accept: 'text/html' } });
  if (!response.ok) throw new Error('Page unavailable');
  return response.text();
}

/** Enhance the server's filtered next-page link; without JS it still navigates. */
export function wireMoreProducts(root = document, read = fetchPage): void {
  const grid = root.querySelector<HTMLElement>('[data-product-grid]');
  const link = root.querySelector<HTMLAnchorElement>('[data-more-products]');
  const status = root.querySelector<HTMLElement>('[data-product-status]');
  if (!grid || !link || !status || link.dataset.enhanced) return;
  link.dataset.enhanced = 'true';
  let busy = false;
  const seen = new Set(Array.from(grid.children, node => node.getAttribute('data-product-id')));

  let observer: IntersectionObserver | undefined;
  const appendPage = async (manual: boolean) => {
    if (busy) return;
    busy = true;
    link.setAttribute('aria-disabled', 'true');
    status.textContent = 'Cargando productos…';
    try {
      const pageUrl = link.href;
      const html = new DOMParser().parseFromString(await read(pageUrl), 'text/html');
      const incoming = html.querySelector('[data-product-grid]');
      if (!incoming) throw new Error('Missing catalogue');
      const batch = root.createDocumentFragment();
      let first: HTMLElement | null = null;
      for (const card of Array.from(incoming.children)) {
        const id = card.getAttribute('data-product-id');
        if (!id || seen.has(id)) continue;
        seen.add(id);
        const copy = root.importNode(card, true);
        first ??= copy.querySelector<HTMLElement>('a[href]');
        batch.append(copy);
      }
      grid.append(batch);
      const next = html.querySelector('[data-more-products]')?.getAttribute('href');
      if (next) link.href = new URL(next, pageUrl).href;
      else { observer?.disconnect(); link.remove(); }
      if (manual) first?.focus({ preventScroll: true });
      status.textContent = grid.dataset.total
        ? `${seen.size} de ${grid.dataset.total} productos.` : `${seen.size} productos.`;
    } catch {
      observer?.disconnect();
      status.textContent = 'No pudimos cargar más productos. Intenta de nuevo.';
    } finally {
      busy = false;
      link.removeAttribute('aria-disabled');
    }
  };
  link.addEventListener('click', event => {
    if (event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    void appendPage(true);
  });
  if ('IntersectionObserver' in window) {
    observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) void appendPage(false);
    }, {rootMargin: '0px 0px 240px'});
    observer.observe(link);
  }
}
