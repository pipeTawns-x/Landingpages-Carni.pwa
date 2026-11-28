import { createRoot } from 'react-dom/client';
import { Testimonios } from '@src/components/Testimonios/Testimonios';
import { initEmbers } from '@src/ui/embers';
import { initSiteShell } from '@src/ui/site-shell';

/**
 * What the Django landing page (backend/ventas/templates/ventas/index.html) needs from the
 * browser. Django already painted the page: the header, the categories, the showcase, the about
 * and contact sections and the footer are plain HTML. This wires the behaviour on top of them.
 *
 * Nothing here talks to Supabase. The catalogue comes from Django, and the cart, the account and
 * the search are links and a form to Django's own pages, so there is no second copy of the cart in
 * localStorage to drift from the real one.
 */

type CarouselInstance = { dispose: () => void };
type BootstrapGlobal = {
  Carousel: {
    new (element: Element, config: Record<string, unknown>): CarouselInstance;
    getInstance: (element: Element) => CarouselInstance | null;
  };
};

const reducedMotion = (): MediaQueryList => window.matchMedia('(prefers-reduced-motion: reduce)');

/** The reviews are an island, as in index.html: their texts live in src/data/resenas.ts. */
function mountReviews(): void {
  const host = document.getElementById('resenasReactRoot');
  if (host) {
    createRoot(host).render(<Testimonios />);
  }
}

/**
 * Bootstrap rotates the showcase every five seconds, so the visitor needs a control to stop it
 * (WCAG 2.2.2), and someone who asked for less motion gets it still from the start. The carousel
 * is built again with `ride: false` when it is paused: pausing an instance is not enough, because
 * Bootstrap resumes a hover-paused carousel when the pointer leaves.
 */
function controlCarousel(): void {
  const carousel = document.getElementById('showcaseCarousel');
  const button = document.querySelector<HTMLButtonElement>('[data-showcase-pause]');
  const bootstrap = (window as unknown as { bootstrap?: BootstrapGlobal }).bootstrap;
  if (!carousel || !bootstrap) {
    return;
  }

  const preference = reducedMotion();
  let chosen: boolean | null = null; // true: the visitor paused it; null: follow the preference
  const paused = (): boolean => chosen ?? preference.matches;

  const apply = (): void => {
    bootstrap.Carousel.getInstance(carousel)?.dispose();
    new bootstrap.Carousel(carousel, {
      ride: paused() ? false : 'carousel',
      interval: 5000,
      pause: 'hover',
      touch: true
    });
    if (button) {
      button.textContent = paused() ? 'Reanudar carrusel' : 'Pausar carrusel';
    }
  };

  if (button) {
    button.hidden = false;
    button.addEventListener('click', () => {
      chosen = !paused();
      apply();
    });
  }
  preference.addEventListener('change', () => {
    chosen = null;
    apply();
  });
  apply();
}

export function initServerStore(): void {
  void import('../../js/modules/ui/hero-video.js');
  void import('../../js/modules/chatbot.js');
  mountReviews();
  initSiteShell();
  initEmbers();
  controlCarousel();
}
