/**
 * El tamaño real de un elemento, al día cuando cambia. El mosaico lo necesita: sus losetas se
 * reparten distinto en un teléfono que en una computadora. Sin `ResizeObserver` se usa el de base.
 */
import { useLayoutEffect, useRef, useState, type RefObject } from 'react';

export interface Caja {
  ancho: number;
  alto: number;
}

export function usarCaja<T extends HTMLElement>(base: Caja): [RefObject<T>, Caja] {
  const referencia = useRef<T>(null);
  const [caja, setCaja] = useState(base);

  useLayoutEffect(() => {
    const elemento = referencia.current;
    if (!elemento) return undefined;
    const medir = (): void => {
      const { clientWidth: ancho, clientHeight: alto } = elemento;
      if (ancho > 0 && alto > 0) setCaja((actual) => (actual.ancho === ancho && actual.alto === alto ? actual : { ancho, alto }));
    };
    medir();
    if (typeof ResizeObserver !== 'function') return undefined;
    const observador = new ResizeObserver(medir);
    observador.observe(elemento);
    return () => observador.disconnect();
  }, []);

  return [referencia, caja];
}
