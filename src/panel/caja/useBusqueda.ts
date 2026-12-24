import { useEffect, useState } from 'react';

/** Debounced search: runs `buscar` 150 ms after the last keystroke, from `minimo` characters on. */
export function useBusqueda<T>(texto: string, minimo: number, buscar: (texto: string) => Promise<T[]>): T[] {
  const [items, setItems] = useState<T[]>([]);

  useEffect(() => {
    const limpio = texto.trim();
    if (limpio.length < minimo) {
      setItems([]);
      return undefined;
    }
    let vigente = true;
    const espera = setTimeout(() => {
      buscar(limpio)
        .then((r) => vigente && setItems(r))
        .catch(() => vigente && setItems([]));
    }, 150);
    return () => {
      vigente = false;
      clearTimeout(espera);
    };
    // `buscar` belongs to the api object, which does not change; the text is what re-runs it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [texto, minimo]);

  return items;
}
