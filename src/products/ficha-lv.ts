/**
 * The product sheet, Louis Vuitton anatomy (L10): two small behaviours the CSS cannot do alone.
 *
 * 1. The slim bar under the header (`[data-ficha-barra]`) shows once the main «Agregar a la bolsa»
 *    button has scrolled up behind the header, and hides again when it comes back. While hidden it is
 *    `inert`, so neither the keyboard nor a screen reader reaches a control nobody can see.
 * 2. The sticky panel: when it is taller than the window, its `top` is lifted (a negative value) so
 *    it scrolls until its foot is on screen and only then sticks. Set through CSSOM, which the
 *    CSP allows (no inline style attribute).
 *
 * The page works without this module: the bar simply never appears and the panel sticks under the
 * header. modern-web-guidance: `scroll-position-aware-elements`, `state-aware-sticky-headers`.
 */

const DEFAULT_HEADER = 72;

/** The `top` a sticky panel needs: under the header, or lifted so its foot stays `gap` above the bottom. */
export function stickyTop(header: number, viewport: number, panel: number, gap = 32): number {
  return Math.min(header + gap, viewport - panel - gap);
}

function headerHeight(root: Document): number {
  const header = root.querySelector<HTMLElement>('.main-header');
  const height = header?.getBoundingClientRect().height ?? 0;
  return height > 0 ? height : DEFAULT_HEADER;
}

function wireBar(root: Document, sheet: HTMLElement): void {
  const bar = root.querySelector<HTMLElement>('[data-ficha-barra]');
  const button = sheet.querySelector<HTMLElement>('.ficha__boton');
  if (!bar || !button || typeof IntersectionObserver === 'undefined') return;

  const observer = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      const show = !entry.isIntersecting && entry.boundingClientRect.bottom <= headerHeight(root);
      if (!show && bar.contains(root.activeElement)) button.focus({ preventScroll: true });
      bar.toggleAttribute('data-visible', show);
      bar.toggleAttribute('inert', !show);
    }
  });
  observer.observe(button);
}

function wireSticky(root: Document, sheet: HTMLElement): void {
  const panel = sheet.querySelector<HTMLElement>('.ficha__cuerpo');
  const view = root.defaultView;
  if (!panel || !view) return;

  const update = () => {
    const top = stickyTop(headerHeight(root), view.innerHeight, panel.getBoundingClientRect().height);
    panel.style.setProperty('--ficha-pegado', `${top}px`);
  };
  update();
  view.addEventListener('resize', update, { passive: true });
  if (typeof ResizeObserver !== 'undefined') new ResizeObserver(update).observe(panel);
}

/** Wires the sheet once; a second call on the same document does nothing. */
export function wireFichaLv(root: Document = document): void {
  const sheet = root.querySelector<HTMLElement>('section[data-ficha]');
  if (!sheet || sheet.dataset.fichaLv) return;
  sheet.dataset.fichaLv = 'on';
  wireBar(root, sheet);
  wireSticky(root, sheet);
}

if (typeof document !== 'undefined') wireFichaLv();
