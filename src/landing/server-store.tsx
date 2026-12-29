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

type CarouselInstance = { next: () => void; prev: () => void; dispose: () => void; pause: () => void; cycle: () => void };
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
 * uses `pause: false`: Bootstrap's native hover pause would otherwise resume a manually paused
 * carousel when the pointer leaves. Hover, focus and hidden
 * tabs are controlled here instead, so none can override an explicit pause or reduced motion.
 */
function controlCarousel(): void {
  const carousel = document.getElementById('showcaseCarousel');
  const button = document.querySelector<HTMLButtonElement>('[data-showcase-pause]');
  const bootstrap = (window as unknown as { bootstrap?: BootstrapGlobal }).bootstrap;
  if (!carousel || !bootstrap) {
    return;
  }

  const preference = reducedMotion();
  const progress = document.querySelector<HTMLElement>('[data-showcase-progress]');
  const countdown = document.querySelector<HTMLElement>('[data-showcase-countdown]');
  const slides = carousel.querySelectorAll<HTMLElement>('.carousel-item');
  // One Bootstrap index drives both the catalogue entry and its three-photo deck.
  const photos = carousel.querySelectorAll<HTMLElement>('[data-cut-photo]');
  function placePhotos(active: number): void {
    photos.forEach((photo, index) => {
      const offset = (index - active + photos.length) % photos.length;
      photo.dataset.position = offset === 0 ? 'front' : offset === 1 ? 'next' : 'previous';
    });
  }
  placePhotos(Math.max(0, Array.from(slides).findIndex(slide => slide.classList.contains('active'))));
  carousel.addEventListener('slide.bs.carousel', event => {
    placePhotos((event as Event & { to: number }).to);
  });
  let chosen: boolean | null = null; // true: the visitor paused it; null: follow the preference
  let hovered = false;
  let focused = false;
  let started = Date.now();
  const paused = (): boolean => (chosen ?? preference.matches) || hovered || focused || document.hidden;
  bootstrap.Carousel.getInstance(carousel)?.dispose();
  const instance = new bootstrap.Carousel(carousel, {
    ride: false, // Only apply() owns playback, including after a native arrow click.
    interval: 5000,
    pause: false,
    touch: true
  });

  // Own the two step controls on this instance; the indicators keep Bootstrap's data API.
  carousel.addEventListener('click', event => {
    const control = (event.target as Element).closest<HTMLButtonElement>('button[data-showcase-step]');
    if (control?.dataset.showcaseStep === 'next') instance.next();
    if (control?.dataset.showcaseStep === 'prev') instance.prev();
  });

  const paintTimer = (): void => {
    const elapsed = paused() ? 0 : Math.min(5000, Date.now() - started);
    if (progress) progress.style.transform = `scaleX(${elapsed / 5000})`;
    if (countdown) countdown.textContent = paused() ? 'En pausa' : `Cambio en ${Math.ceil((5000 - elapsed) / 1000)} s`;
  };

  const apply = (): void => {
    // Keep one instance: disposing during a slide can invalidate Bootstrap's transition callback.
    instance.pause();
    if (!paused()) instance.cycle();
    if (button) {
      const explicitlyPaused = chosen ?? preference.matches;
      button.textContent = explicitlyPaused ? 'Reanudar carrusel' : 'Pausar carrusel';
      button.setAttribute('aria-pressed', String(explicitlyPaused));
    }
    started = Date.now();
    paintTimer();
  };

  if (button) {
    button.hidden = false;
    button.addEventListener('click', () => {
      chosen = !(chosen ?? preference.matches);
      apply();
    });
  }
  if (countdown) countdown.hidden = false;
  carousel.addEventListener('mouseenter', () => { hovered = true; apply(); });
  carousel.addEventListener('mouseleave', () => { hovered = false; apply(); });
  carousel.addEventListener('focusin', () => { focused = true; apply(); });
  carousel.addEventListener('focusout', event => {
    if (!carousel.contains(event.relatedTarget as Node | null)) {
      focused = false;
      apply();
    }
  });
  document.addEventListener('visibilitychange', apply);
  carousel.addEventListener('slid.bs.carousel', event => {
    const active = (event as Event & { to: number }).to;
    slides.forEach((slide, index) => slide.setAttribute('aria-hidden', String(index !== active)));
    apply(); // Restart the five seconds from the settled slide, not its transition start.
  });
  preference.addEventListener('change', () => {
    chosen = null;
    apply();
  });
  apply();
  window.setInterval(paintTimer, 100);
}

export function initServerStore(): void {
  void import('../../js/modules/ui/hero-video.js');
  void import('@src/asistente/montar').then(({ montarChat }) => montarChat());
  mountReviews();
  initSiteShell();
  initEmbers();
  controlCarousel();
}
