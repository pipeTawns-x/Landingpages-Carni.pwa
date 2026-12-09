/**
 * The soft ripple of a press. One listener on the document serves every `.boton-cobre`, the ones
 * the Django header prints and the React ones. With reduced motion there is no ripple.
 */
const SELECTOR = '.boton-cobre';
const documentosActivos = new WeakSet<Document>();

const sinMovimiento = (): boolean => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Adds one wave at (x, y) inside the button, in a clipped layer, and removes it when it ends. */
export function crearOnda(boton: HTMLElement, x: number, y: number): void {
  let capa = boton.querySelector<HTMLElement>(':scope > .boton-cobre__ondas');
  if (!capa) {
    capa = document.createElement('span');
    capa.className = 'boton-cobre__ondas';
    capa.setAttribute('aria-hidden', 'true');
    boton.append(capa);
  }
  const onda = document.createElement('span');
  onda.className = 'boton-cobre__onda';
  onda.style.setProperty('--onda-x', `${x}px`);
  onda.style.setProperty('--onda-y', `${y}px`);
  onda.style.setProperty('--onda-tam', `${Math.max(boton.offsetWidth, boton.offsetHeight, 48) * 2}px`);
  onda.addEventListener('animationend', () => onda.remove(), { once: true });
  capa.append(onda);
}

export function activarBotonesCobre(raiz: Document = document): void {
  if (documentosActivos.has(raiz)) return;
  documentosActivos.add(raiz);
  raiz.addEventListener('pointerdown', (evento) => {
    const destino = evento.target instanceof Element ? evento.target.closest<HTMLElement>(SELECTOR) : null;
    if (!destino || sinMovimiento()) return;
    const caja = destino.getBoundingClientRect();
    crearOnda(destino, evento.clientX - caja.left, evento.clientY - caja.top);
  });
}
