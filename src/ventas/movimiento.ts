/**
 * ¿La persona pidió menos movimiento? Lo dice `prefers-reduced-motion`, y esta isla lo respeta en
 * todo lo que se mueve: las cifras que cuentan, las barras, el reacomodo del ranking.
 *
 * Se lee con `useSyncExternalStore` para que, si la persona cambia el ajuste con la página abierta,
 * la isla lo note al instante. Sin `matchMedia` (un navegador sin él, o pruebas) se anima.
 */
import { useSyncExternalStore } from 'react';

const CONSULTA = '(prefers-reduced-motion: reduce)';

function suscribir(avisar: () => void): () => void {
  if (typeof window.matchMedia !== 'function') return () => undefined;
  const consulta = window.matchMedia(CONSULTA);
  consulta.addEventListener('change', avisar);
  return () => consulta.removeEventListener('change', avisar);
}

function leer(): boolean {
  return typeof window.matchMedia === 'function' && window.matchMedia(CONSULTA).matches;
}

export function usarMovimientoReducido(): boolean {
  return useSyncExternalStore(suscribir, leer, () => false);
}

/** La curva de salida fuerte del diseño (`--ease-out-strong`): arranca rápido y se asienta sin rebotar. */
export const CURVA: [number, number, number, number] = [0.23, 1, 0.32, 1];
