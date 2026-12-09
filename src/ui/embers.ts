import { mountStoreHearth } from './store-hearth';
/**
 * The black background with embers, fire and smoke of the store and the panel: one module for
 * every page (S19.6, #3439 §1). Markup only opts in:
 * - `<body data-embers>` paints a fixed layer behind the whole page;
 * - `[data-embers-local]` paints a layer inside that section only (the landing's Contact).
 *
 * The layer is a <canvas> created here, `aria-hidden`, under the content (`z-index: -1` for the
 * page, `0` under a section whose children sit at `1`), so it never covers text or controls and
 * never takes a click. Drawing is the only per-frame work: no layout property is touched.
 * With `prefers-reduced-motion: reduce` one still frame is painted and nothing moves; a hidden
 * tab or a section out of view stops the loop. No inline style is written (CSP style-src 'self'):
 * the canvas is placed by css/components/embers.css.
 */

interface Ember {
  x: number;
  y: number;
  r: number;
  vy: number;
  sway: number;
  phase: number;
  life: number;
  hue: number;
}

interface Puff {
  x: number;
  y: number;
  r: number;
  vy: number;
  alpha: number;
}

export interface EmberFieldOptions {
  /** Embers per 100 000 px² of canvas; the field keeps between 12 and 90. */
  density?: number;
  /** Paint the fire glow along the bottom edge. */
  glow?: boolean;
}

const MAX_DPR = 2;
const reducedMotion = (): boolean =>
  window.matchMedia('(prefers-reduced-motion: reduce)').matches;

function rand(min: number, max: number): number {
  return min + Math.random() * (max - min);
}

/**
 * Draws a field of embers, smoke and glow on `canvas`, sized to `host`. Returns a function that
 * stops it and removes its listeners.
 */
export function createEmberField(
  canvas: HTMLCanvasElement,
  host: HTMLElement | Window,
  options: EmberFieldOptions = {}
): () => void {
  const context = canvas.getContext('2d');
  if (!context) {
    return () => {};
  }
  const density = options.density ?? 4;
  const glow = options.glow ?? true;
  let width = 0;
  let height = 0;
  let embers: Ember[] = [];
  let puffs: Puff[] = [];
  let frame = 0;
  let running = false;
  let last = 0;

  const spawn = (fromBottom: boolean): Ember => ({
    x: rand(0, width),
    y: fromBottom ? height + rand(0, 40) : rand(0, height),
    r: rand(0.6, 2.2),
    vy: rand(18, 55),
    sway: rand(6, 22),
    phase: rand(0, Math.PI * 2),
    life: rand(0.55, 1),
    hue: rand(14, 38)
  });

  const resize = (): void => {
    const box =
      host instanceof Window
        ? { width: window.innerWidth, height: window.innerHeight }
        : host.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, MAX_DPR);
    width = Math.max(1, Math.round(box.width));
    height = Math.max(1, Math.round(box.height));
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    context.setTransform(dpr, 0, 0, dpr, 0, 0);
    const count = Math.min(90, Math.max(12, Math.round(((width * height) / 100000) * density)));
    embers = Array.from({ length: count }, () => spawn(false));
    puffs = Array.from({ length: 5 }, () => ({
      x: rand(0, width),
      y: rand(height * 0.35, height),
      r: rand(width * 0.18, width * 0.36),
      vy: rand(4, 10),
      alpha: rand(0.025, 0.06)
    }));
  };

  const paint = (seconds: number, step: number): void => {
    context.clearRect(0, 0, width, height);

    if (glow) {
      const fire = context.createLinearGradient(0, height, 0, height * 0.55);
      fire.addColorStop(0, 'rgba(196, 58, 14, 0.30)');
      fire.addColorStop(0.45, 'rgba(120, 28, 8, 0.12)');
      fire.addColorStop(1, 'rgba(0, 0, 0, 0)');
      context.fillStyle = fire;
      context.fillRect(0, height * 0.55, width, height * 0.45);
    }

    for (const puff of puffs) {
      puff.y -= puff.vy * step;
      if (puff.y + puff.r < 0) {
        puff.y = height + puff.r;
        puff.x = rand(0, width);
      }
      const smoke = context.createRadialGradient(puff.x, puff.y, 0, puff.x, puff.y, puff.r);
      smoke.addColorStop(0, `rgba(150, 140, 130, ${puff.alpha})`);
      smoke.addColorStop(1, 'rgba(150, 140, 130, 0)');
      context.fillStyle = smoke;
      context.fillRect(puff.x - puff.r, puff.y - puff.r, puff.r * 2, puff.r * 2);
    }

    context.globalCompositeOperation = 'lighter';
    for (let index = 0; index < embers.length; index += 1) {
      const ember = embers[index];
      ember.y -= ember.vy * step;
      const x = ember.x + Math.sin(seconds * 1.3 + ember.phase) * ember.sway;
      const climb = 1 - ember.y / height;
      const flicker = 0.65 + 0.35 * Math.sin(seconds * 9 + ember.phase * 3);
      const alpha = Math.max(0, ember.life * (1 - climb * 0.9) * flicker);
      if (ember.y < -10 || alpha <= 0.01) {
        embers[index] = spawn(true);
        continue;
      }
      const halo = context.createRadialGradient(x, ember.y, 0, x, ember.y, ember.r * 5);
      halo.addColorStop(0, `hsla(${ember.hue}, 100%, 62%, ${alpha})`);
      halo.addColorStop(0.35, `hsla(${ember.hue - 8}, 100%, 45%, ${alpha * 0.45})`);
      halo.addColorStop(1, 'hsla(10, 100%, 30%, 0)');
      context.fillStyle = halo;
      context.fillRect(x - ember.r * 5, ember.y - ember.r * 5, ember.r * 10, ember.r * 10);
    }
    context.globalCompositeOperation = 'source-over';
  };

  const tick = (now: number): void => {
    if (!running) {
      return;
    }
    const step = last ? Math.min((now - last) / 1000, 0.05) : 0.016;
    last = now;
    paint(now / 1000, step);
    frame = window.requestAnimationFrame(tick);
  };

  const start = (): void => {
    if (running || reducedMotion() || document.hidden) {
      return;
    }
    running = true;
    last = 0;
    frame = window.requestAnimationFrame(tick);
  };

  const stop = (): void => {
    running = false;
    window.cancelAnimationFrame(frame);
  };

  const still = (): void => {
    stop();
    paint(0, 0);
  };

  const onResize = (): void => {
    resize();
    if (!running) {
      paint(0, 0);
    }
  };
  const onVisibility = (): void => (document.hidden ? stop() : start());
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const onMotion = (): void => (motion.matches ? still() : start());

  resize();
  paint(0, 0);
  window.addEventListener('resize', onResize, { passive: true });
  document.addEventListener('visibilitychange', onVisibility);
  motion.addEventListener('change', onMotion);

  let observer: IntersectionObserver | null = null;
  if (host instanceof Window) {
    start();
  } else {
    observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        start();
      } else {
        stop();
      }
    });
    observer.observe(host);
  }

  return () => {
    stop();
    observer?.disconnect();
    window.removeEventListener('resize', onResize);
    document.removeEventListener('visibilitychange', onVisibility);
    motion.removeEventListener('change', onMotion);
  };
}

function layer(className: string): HTMLCanvasElement {
  const canvas = document.createElement('canvas');
  canvas.className = className;
  canvas.setAttribute('aria-hidden', 'true');
  return canvas;
}

/** Paints every ember layer the page asks for. Returns one function that stops them all. */
export function initEmbers(root: Document = document): () => void {
  const stops: Array<() => void> = [];
  if (root.body?.hasAttribute('data-store-hearth')) {
    stops.push(mountStoreHearth(root));
  } else if (root.body?.hasAttribute('data-embers')) {
    const canvas = layer('embers-layer embers-layer--page');
    root.body.prepend(canvas);
    stops.push(createEmberField(canvas, window, { density: 3 }));
  }
  root.querySelectorAll<HTMLElement>('[data-embers-local]').forEach((section) => {
    const canvas = layer('embers-layer embers-layer--local');
    section.prepend(canvas);
    stops.push(createEmberField(canvas, section, { density: 6 }));
  });
  return () => stops.forEach((stop) => stop());
}
