import { useCallback, useEffect, useRef, useState } from 'react';
import { fallaDe, type Falla } from '@src/cuenta/fallas';
import { api } from '@src/lib/api';
import type { PedidoDeTrabajo, Tablero } from './tipos';
import type { Avisos } from './useAvisos';

export const NUEVOS = 'new';
const CADA_CUANTO_MS = 20_000;
/** What nobody has touched a minute after it arrived is said once more. */
const OTRA_VEZ_MS = 60_000;
/** Three questions in a row without an answer: a minute without knowing about new orders. */
const SIN_RESPUESTA = 3;
const SE_CORTO = 'Ya no te están llegando pedidos.';

export type Aviso = { texto: string; error: boolean };

/** The card in its new stage before the server answers, so it does not jump back and forth. */
export function adelantar(tablero: Tablero, pedido: PedidoDeTrabajo, a: string): Tablero {
  const sin = (lista: PedidoDeTrabajo[]) => lista.filter((uno) => uno.id !== pedido.id);
  const pedidos = Object.fromEntries(Object.entries(tablero.pedidos).map(([id, lista]) => [id, sin(lista)]));
  if (a in pedidos) pedidos[a] = [{ ...pedido, mueve: null }, ...pedidos[a]];
  return { ...tablero, pedidos, nuevos: sin(tablero.nuevos), pendientes: sin(tablero.pendientes) };
}

/** Where an order shows up first on each board. */
function porAtender({ papel, modo, nuevos, pedidos }: Tablero): PedidoDeTrabajo[] {
  if (papel === 'repartidor') return pedidos.ready ?? [];
  return modo === 'libre' ? nuevos : (pedidos.taken ?? []);
}

/** What was not there a moment ago: it came in, the store dealt it out, or it can go out now. */
function recienLlegados(antes: Tablero | null, ahora: Tablero): PedidoDeTrabajo[] {
  if (!antes) return [];
  const enMano = [...Object.values(antes.pedidos).flat(), ...antes.pendientes];
  // Dealt out, an order that was there for anybody is now theirs, and that is news too.
  const estaban = new Set([...enMano, ...(ahora.modo === 'libre' ? antes.nuevos : [])].map(({ id }) => id));
  return porAtender(ahora).filter(({ id }) => !estaban.has(id));
}

/** What the board says of them: the number, and nothing of the customer. */
export function anuncio({ papel, modo }: Tablero, llegaron: PedidoDeTrabajo[], seguido = false): string {
  const varios = llegaron.length > 1;
  const cual = varios ? `${llegaron.length} pedidos` : `el ${seguido ? '' : 'pedido '}${llegaron[0].folio}`;
  if (papel === 'repartidor') {
    return varios ? `Hay ${cual} listos para llevar.` : `El pedido ${llegaron[0].folio} está listo para llevar.`;
  }
  if (modo === 'automatico') return `${varios ? 'Te tocaron' : 'Te tocó'} ${cual}.`;
  return `${varios ? 'Entraron' : 'Entró'} ${cual}.`;
}

const siguenAhi = (esperan: PedidoDeTrabajo[]): string =>
  esperan.length > 1 ? `Hay ${esperan.length} pedidos esperando.` : `El pedido ${esperan[0].folio} sigue esperando.`;

/** What comes with «Ya lo tomó Luis»: the board as it is now, with what is left to take. */
const tableroDe = (error: unknown): Tablero | undefined =>
  (error as { response?: { data?: { tablero?: Tablero } } })?.response?.data?.tablero;

/**
 * The board of whoever is signed in. It asks again every 20 seconds while the page is in view, and
 * every move brings the whole board back, so what the others did shows up too. With the bell on it
 * also asks behind another window, while the store is open: whoever asks counts as being here
 * (`cuentas/turnos.py`), and a page left open at night must not go on receiving orders.
 */
export function useTablero({ encendidos, llamar }: Pick<Avisos, 'encendidos' | 'llamar'>) {
  const [tablero, setTablero] = useState<Tablero | null>(null);
  const [falla, setFalla] = useState<Falla | null>(null);
  const [aviso, setAviso] = useState<Aviso | null>(null);
  const [enCurso, setEnCurso] = useState<string | null>(null);
  const [llegados, setLlegados] = useState<string[]>([]);
  const ocupado = useRef(false);
  const movidas = useRef(0);
  const anterior = useRef<Tablero | null>(null);
  const vivo = useRef(true);
  const sinRespuesta = useRef(0);
  const cortado = useRef(false);
  const recordatorio = useRef(0);
  const deFondo = encendidos && tablero?.abierta === true;

  /** The board as the store has it now. What was not there a moment ago rings, and is returned. */
  const recibir = useCallback(
    (data: Tablero): PedidoDeTrabajo[] => {
      const llegaron = recienLlegados(anterior.current, data);
      anterior.current = data;
      sinRespuesta.current = 0;
      cortado.current = false;
      setTablero(data);
      setFalla(null);
      if (!llegaron.length) return llegaron;
      setLlegados((antes) => [...antes, ...llegaron.map(({ id }) => id)]);
      llamar(anuncio(data, llegaron));
      window.clearTimeout(recordatorio.current);
      // Who delivers may be on the road, where insisting does not help.
      if (data.papel === 'carnicero') {
        recordatorio.current = window.setTimeout(() => {
          const esperan = anterior.current ? porAtender(anterior.current) : [];
          if (esperan.length) llamar(siguenAhi(esperan));
        }, OTRA_VEZ_MS);
      }
      return llegaron;
    },
    [llamar]
  );

  const traer = useCallback(async () => {
    if (ocupado.current) return;
    const alPreguntar = movidas.current;
    try {
      const { data } = await api.get<Tablero>('trabajo/tablero/');
      // A board asked before a move does not know about it: the answer of the move is the good one.
      if (!vivo.current || ocupado.current || movidas.current !== alPreguntar) return;
      // What just arrived is said now, over the message of the last move.
      if (recibir(data).length) setAviso(null);
    } catch (error) {
      if (!vivo.current) return;
      const nueva = fallaDe(error);
      sinRespuesta.current += 1;
      // With a board on screen one lost question is not news: the next turn asks again.
      if (anterior.current && !nueva.sinCuenta && sinRespuesta.current < SIN_RESPUESTA) return;
      setFalla(anterior.current ? { ...nueva, mensaje: `${SE_CORTO} ${nueva.mensaje}` } : nueva);
      // A silent board looks like a quiet day, so this rings as well.
      if (anterior.current && !cortado.current) llamar(SE_CORTO);
      cortado.current = true;
    }
  }, [llamar, recibir]);

  useEffect(() => {
    vivo.current = true;
    void traer();
    return () => {
      vivo.current = false;
      window.clearTimeout(recordatorio.current);
    };
  }, [traer]);

  useEffect(() => {
    const siToca = () => {
      if (deFondo || document.visibilityState === 'visible') void traer();
    };
    const reloj = window.setInterval(siToca, CADA_CUANTO_MS);
    document.addEventListener('visibilitychange', siToca);
    return () => {
      window.clearInterval(reloj);
      document.removeEventListener('visibilitychange', siToca);
    };
  }, [traer, deFondo]);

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
      const llegaron = recibir(data);
      const hecho = `Pedido ${pedido.folio}: ${donde ?? 'listo'}.`;
      setAviso({ texto: llegaron.length ? `${hecho} ${anuncio(data, llegaron, true)}` : hecho, error: false });
      return true;
    } catch (error) {
      if (!vivo.current) return false;
      const vigente = tableroDe(error);
      if (vigente) recibir(vigente);
      else setTablero(antes);
      setAviso({ texto: fallaDe(error).mensaje, error: true });
      return false;
    } finally {
      ocupado.current = false;
      if (vivo.current) setEnCurso(null);
    }
  }

  /** What arrived and is still where it arrived: it goes away by itself when somebody takes it. */
  const esperan = tablero ? porAtender(tablero).filter(({ id }) => llegados.includes(id)) : [];

  return { tablero, falla, aviso, esperan, enCurso, traer, mover, avisar: setAviso };
}
