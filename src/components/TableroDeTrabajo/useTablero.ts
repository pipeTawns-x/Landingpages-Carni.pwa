import { useCallback, useEffect, useRef, useState } from 'react';
import { fallaDe, type Falla } from '@src/cuenta/fallas';
import { api } from '@src/lib/api';
import type { PedidoDeTrabajo, Tablero } from './tipos';

export const NUEVOS = 'new';
const CADA_CUANTO_MS = 20_000;

export type Aviso = { texto: string; error: boolean };

/** The card in its new stage before the server answers, so it does not jump back and forth. */
export function adelantar(tablero: Tablero, pedido: PedidoDeTrabajo, a: string): Tablero {
  const sin = (lista: PedidoDeTrabajo[]) => lista.filter((uno) => uno.id !== pedido.id);
  const pedidos = Object.fromEntries(Object.entries(tablero.pedidos).map(([id, lista]) => [id, sin(lista)]));
  if (a in pedidos) pedidos[a] = [{ ...pedido, mueve: null }, ...pedidos[a]];
  return { ...tablero, pedidos, nuevos: sin(tablero.nuevos), pendientes: sin(tablero.pendientes) };
}

/** An order that was not in their hands a moment ago: the store just gave it to them. */
export function recienLlegado(antes: Tablero | null, ahora: Tablero): PedidoDeTrabajo | undefined {
  if (!antes || ahora.modo !== 'automatico' || ahora.papel !== 'carnicero') return undefined;
  const tenia = new Set(Object.values(antes.pedidos).flatMap((lista) => lista.map(({ id }) => id)));
  return ahora.pedidos.taken?.find(({ id }) => !tenia.has(id));
}

/** What comes with «Ya lo tomó Luis»: the board as it is now, with what is left to take. */
const tableroDe = (error: unknown): Tablero | undefined =>
  (error as { response?: { data?: { tablero?: Tablero } } })?.response?.data?.tablero;

/**
 * The board of whoever is signed in. It asks again every 20 seconds while the page is in view, and
 * every move brings the whole board back, so what the others did shows up too.
 */
export function useTablero() {
  const [tablero, setTablero] = useState<Tablero | null>(null);
  const [falla, setFalla] = useState<Falla | null>(null);
  const [aviso, setAviso] = useState<Aviso | null>(null);
  const [enCurso, setEnCurso] = useState<string | null>(null);
  const ocupado = useRef(false);
  const movidas = useRef(0);
  const anterior = useRef<Tablero | null>(null);
  const vivo = useRef(true);

  const traer = useCallback(async () => {
    if (ocupado.current) return;
    const alPreguntar = movidas.current;
    try {
      const { data } = await api.get<Tablero>('trabajo/tablero/');
      // A board asked before a move does not know about it: the answer of the move is the good one.
      if (!vivo.current || ocupado.current || movidas.current !== alPreguntar) return;
      const nuevo = recienLlegado(anterior.current, data);
      if (nuevo) setAviso({ texto: `Te tocó el pedido ${nuevo.folio}.`, error: false });
      anterior.current = data;
      setTablero(data);
      setFalla(null);
    } catch (error) {
      // A board already on screen stays: the next turn asks again.
      if (vivo.current) setFalla(fallaDe(error));
    }
  }, []);

  useEffect(() => {
    vivo.current = true;
    void traer();
    const siSeVe = () => {
      if (document.visibilityState === 'visible') void traer();
    };
    const reloj = window.setInterval(siSeVe, CADA_CUANTO_MS);
    document.addEventListener('visibilitychange', siSeVe);
    return () => {
      vivo.current = false;
      window.clearInterval(reloj);
      document.removeEventListener('visibilitychange', siSeVe);
    };
  }, [traer]);

  /** True when the store took the move. What it refuses is said, and the card goes back. */
  async function mover(pedido: PedidoDeTrabajo, a: string, codigo = ''): Promise<boolean> {
    if (ocupado.current || !tablero) return false;
    const antes = tablero;
    ocupado.current = true;
    movidas.current += 1;
    setEnCurso(pedido.id);
    setAviso(null);
    // Against a code the card waits: it may be the wrong one.
    if (!codigo) setTablero(adelantar(antes, pedido, a));
    try {
      const { data } = await api.post<Tablero>(`trabajo/pedidos/${pedido.id}/mover/`, codigo ? { a, codigo } : { a });
      if (!vivo.current) return true;
      const donde = data.columnas.find((columna) => columna.id === a)?.titulo.toLowerCase();
      const siguiente = recienLlegado(antes, data);
      const hecho = `Pedido ${pedido.folio}: ${donde ?? 'listo'}.`;
      setAviso({ texto: siguiente ? `${hecho} Te tocó el ${siguiente.folio}.` : hecho, error: false });
      anterior.current = data;
      setTablero(data);
      return true;
    } catch (error) {
      if (!vivo.current) return false;
      const vigente = tableroDe(error) ?? antes;
      anterior.current = vigente;
      setTablero(vigente);
      setAviso({ texto: fallaDe(error).mensaje, error: true });
      return false;
    } finally {
      ocupado.current = false;
      if (vivo.current) setEnCurso(null);
    }
  }

  return { tablero, falla, aviso, enCurso, traer, mover, avisar: setAviso };
}
