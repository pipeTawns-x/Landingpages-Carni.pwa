/**
 * The animated background of the panel: the five stills of the store's scene (src/boutique), which
 * dissolve into each other with the scroll and, when the page rests, one by one on their own. The
 * people of the shop move while the panel is open, and a page that does not scroll moves too.
 *
 * It stops with reduced motion (the stylesheet shows the first still), in a hidden tab, and with
 * the «Vidrio» switch off, which is the way to pause it (WCAG 2.2.2).
 */
export const TOMAS = 5;
export const PAUSA_MS = 8000;
export const CAMBIO_MS = 1800;

/** A round trip over the stills, 0 to 4 and back, so the last one never jumps to the first. */
export function vaiven(posicion: number): number {
  const ultimo = TOMAS - 1;
  const vuelta = 2 * ultimo;
  const resto = ((posicion % vuelta) + vuelta) % vuelta;
  return resto <= ultimo ? resto : vuelta - resto;
}

/** Which still is on screen and how much of the next one shows: each holds, then dissolves. */
export function disolvencia(posicion: number): { base: number; mezcla: number } {
  const base = Math.min(Math.floor(posicion), TOMAS - 1);
  if (base === TOMAS - 1) return { base, mezcla: 0 };
  const avance = Math.max(0, Math.min(1, (posicion - base - 0.2) / 0.65));
  return { base, mezcla: avance * avance * (3 - 2 * avance) };
}

/** How many stills the background has moved by itself after `ms`: it rests, then changes. */
export function ambiente(ms: number): number {
  const ciclo = PAUSA_MS + CAMBIO_MS;
  const vueltas = Math.floor(ms / ciclo);
  return vueltas + Math.max(0, ms - vueltas * ciclo - PAUSA_MS) / CAMBIO_MS;
}

/** Milliseconds until the next change starts; 0 while one is happening. */
export function espera(ms: number): number {
  return Math.max(0, PAUSA_MS - (ms % (PAUSA_MS + CAMBIO_MS)));
}

/** How far down the page is, 0 to 1: its own pane on a phone (`data-desliza`), or the window. */
export function bajada(): number {
  const panel = document.querySelector<HTMLElement>('[data-desliza]');
  const propio = panel && getComputedStyle(panel).overflowY === 'auto' ? panel : null;
  const recorrido = propio ? propio.scrollHeight - propio.clientHeight : document.documentElement.scrollHeight - innerHeight;
  return recorrido > 0 ? Math.max(0, Math.min(1, (propio ? propio.scrollTop : scrollY) / recorrido)) : 0;
}

type Direccion = (toma: number, ancho: 768 | 1440) => string | undefined;

export function animarEscena(escena: HTMLElement, direccion: Direccion): () => void {
  const lienzo = escena.querySelector('canvas');
  const ctx = lienzo?.getContext('2d');
  if (!lienzo || !ctx) return () => undefined;
  const quieto = matchMedia('(prefers-reduced-motion: reduce)');
  const fotos = new Map<string, HTMLImageElement>();
  let cuadro = 0;
  let reloj: ReturnType<typeof setTimeout> | undefined;
  let ultima = '';
  let transcurrido = 0;
  let desde = performance.now();

  const pausada = () => quieto.matches || document.hidden || document.documentElement.dataset.superficie === 'solido';
  const pedir = () => {
    if (!cuadro) cuadro = requestAnimationFrame(pintar);
  };

  function foto(toma: number, ancho: 768 | 1440): HTMLImageElement | null {
    const clave = `${toma}:${ancho}`;
    let imagen = fotos.get(clave);
    if (!imagen) {
      imagen = new Image();
      fotos.set(clave, imagen);
      imagen.decoding = 'async';
      imagen.onload = pedir;
      imagen.src = direccion(toma, ancho) ?? '';
    }
    return imagen.complete && imagen.naturalWidth ? imagen : null;
  }

  function pintar(ahora: number): void {
    cuadro = 0;
    if (quieto.matches || document.hidden || !lienzo || !ctx) return;
    if (!pausada()) transcurrido += Math.max(0, ahora - desde);
    desde = ahora;
    const { base, mezcla } = disolvencia(vaiven(bajada() * (TOMAS - 1) + ambiente(transcurrido)));
    const ancho = innerWidth <= 700 ? 768 : 1440;
    const actual = foto(base, ancho);
    // The next still is asked for while the current one rests, so a change never waits for it.
    const siguiente = foto(Math.min(base + 1, TOMAS - 1), ancho);
    if (actual) {
      const parte = siguiente ? mezcla : 0;
      const clave = `${ancho}:${base}:${parte.toFixed(3)}`;
      if (clave !== ultima) {
        ultima = clave;
        if (lienzo.width !== actual.naturalWidth) {
          lienzo.width = actual.naturalWidth;
          lienzo.height = actual.naturalHeight;
        }
        ctx.globalAlpha = 1;
        ctx.drawImage(actual, 0, 0, lienzo.width, lienzo.height);
        if (parte && siguiente) {
          ctx.globalAlpha = parte;
          ctx.drawImage(siguiente, 0, 0, lienzo.width, lienzo.height);
          ctx.globalAlpha = 1;
        }
        escena.dataset.frame = String(base + 1);
      }
    }
    clearTimeout(reloj);
    if (pausada()) return;
    const falta = espera(transcurrido);
    if (falta === 0) pedir();
    else reloj = setTimeout(pedir, falta);
  }

  const alVolver = () => {
    desde = performance.now();
    pedir();
  };
  // `capture` hears the pane too: its scroll does not bubble up to the window.
  addEventListener('scroll', pedir, { passive: true, capture: true });
  addEventListener('resize', pedir, { passive: true });
  addEventListener('pageshow', alVolver);
  document.addEventListener('visibilitychange', alVolver);
  quieto.addEventListener('change', alVolver);
  pedir();
  return () => {
    clearTimeout(reloj);
    cancelAnimationFrame(cuadro);
    removeEventListener('scroll', pedir, { capture: true });
    removeEventListener('resize', pedir);
    removeEventListener('pageshow', alVolver);
    document.removeEventListener('visibilitychange', alVolver);
    quieto.removeEventListener('change', alVolver);
  };
}
