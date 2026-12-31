import { useEffect, useMemo, useState } from 'react';
import './styles.css';
import { Cargando, Fallo } from '@src/cuenta/Estados';
import { useMedia } from '@src/panel/comun/useMedia';
import { Kanban } from '@src/panel/pedidos/Kanban';
import { TarjetaDeTrabajo } from './TarjetaDeTrabajo';
import type { PedidoDeTrabajo, Tablero } from './tipos';
import { NUEVOS, useTablero } from './useTablero';

const AVISO_MS = 5000;
const OTRO_PASO = 'Ese paso no te toca.';

/** Where each one takes their own orders, who prepares also sees what nobody has taken. */
const eligen = ({ papel, modo }: Tablero): boolean => papel === 'carnicero' && modo === 'libre';

function columnasDe(tablero: Tablero) {
  return eligen(tablero)
    ? [{ id: NUEVOS, titulo: 'Nuevos', corto: 'Nuevos' }, ...tablero.columnas]
    : tablero.columnas;
}

/** «Listo» is two piles: what the customer picks up and what goes out to be delivered. */
function pilas(lista: PedidoDeTrabajo[]): PedidoDeTrabajo[] {
  return [...lista].sort((a, b) => Number(a.tipo === 'delivery') - Number(b.tipo === 'delivery'));
}

function queHacer(tablero: Tablero, amplio: boolean): string {
  if (tablero.papel === 'repartidor') return 'Sal con un pedido para ver su dirección.';
  if (!eligen(tablero)) return 'Los pedidos te llegan solos: termina uno y te toca el siguiente.';
  return amplio
    ? 'Toma uno nuevo y llévalo de etapa en etapa: arrástralo o usa su botón.'
    : 'Desliza la tarjeta a la derecha, o usa su botón.';
}

/** The card the person is dragging flies over the window of the account, which is a modal dialog. */
function useCapa(): HTMLElement | null {
  const [capa, setCapa] = useState<HTMLElement | null>(null);
  useEffect(() => {
    const encima = document.createElement('div');
    encima.className = 'trabajo trabajo-vuelo';
    encima.setAttribute('popover', 'manual');
    document.body.append(encima);
    encima.showPopover?.();
    setCapa(encima);
    return () => encima.remove();
  }, []);
  return capa;
}

/** The kanban of whoever works in the store, with only their orders and only their stages. */
export default function TableroDeTrabajo(): JSX.Element {
  const { tablero, falla, aviso, enCurso, traer, mover, avisar } = useTablero();
  const [pidiendo, setPidiendo] = useState<string | null>(null);
  const amplio = useMedia('(min-width: 48rem)');
  const capa = useCapa();

  useEffect(() => {
    if (!aviso || aviso.error) return undefined;
    const reloj = window.setTimeout(() => avisar(null), AVISO_MS);
    return () => window.clearTimeout(reloj);
  }, [aviso, avisar]);

  const items = useMemo(() => {
    if (!tablero) return {};
    const listas: Record<string, PedidoDeTrabajo[]> = { [NUEVOS]: tablero.nuevos, ...tablero.pedidos };
    if (tablero.papel === 'carnicero') listas.ready = pilas(tablero.pedidos.ready ?? []);
    if (!eligen(tablero)) delete listas[NUEVOS];
    return listas;
  }, [tablero]);

  if (!tablero) return falla ? <Fallo falla={falla} reintentar={() => void traer()} /> : <Cargando />;

  const reparte = tablero.papel === 'repartidor';
  const primeros = new Map<string, string>();
  if (!reparte) {
    for (const pedido of items.ready ?? []) {
      const grupo = pedido.tipo === 'delivery' ? 'Listo para envío' : 'Listo para recoger';
      if (![...primeros.values()].includes(grupo)) primeros.set(pedido.id, grupo);
    }
  }

  async function avanzar(pedido: PedidoDeTrabajo, codigo?: string): Promise<boolean> {
    if (!pedido.mueve) return false;
    const listo = await mover(pedido, pedido.mueve.a, codigo);
    if (listo) setPidiendo(null);
    return listo;
  }

  function alSoltar(origen: string, indice: number, destino: string) {
    const pedido = items[origen]?.[indice];
    if (!pedido) return;
    // A new order can be dropped straight on «En preparación»: it is taken on the way.
    const directo = origen === NUEVOS && destino === 'preparing';
    if (destino !== pedido.mueve?.a && !directo) avisar({ texto: OTRO_PASO, error: true });
    else if (pedido.pide_codigo) setPidiendo(pedido.id);
    else void mover(pedido, destino);
  }

  const tarjeta = (pedido: PedidoDeTrabajo) => (
    <TarjetaDeTrabajo
      pedido={pedido}
      desliza={!amplio}
      ocupada={enCurso === pedido.id}
      pidiendo={pidiendo === pedido.id}
      alMover={avanzar}
      alPedirCodigo={setPidiendo}
    />
  );

  return (
    <div className="trabajo" data-papel={tablero.papel}>
      <header className="trabajo__cabeza">
        <h3>{reparte ? 'Hoy repartes' : 'Tus pedidos'}</h3>
        <p>{queHacer(tablero, amplio)}</p>
        {tablero.en_fila ? (
          <p className="trabajo__fila">
            {tablero.en_fila === 1 ? '1 pedido en la fila' : `${tablero.en_fila} pedidos en la fila`}
          </p>
        ) : null}
      </header>
      <div role="status" aria-live="polite" className={aviso ? 'trabajo__aviso' : 'visually-hidden'} data-error={aviso?.error ? '' : undefined}>
        {aviso?.texto}
      </div>
      {tablero.pendientes.length ? (
        <section className="trabajo__pendientes" aria-labelledby="trabajo-pendientes">
          <h4 id="trabajo-pendientes">{reparte ? 'Termina antes de salir' : 'Te falta entregar'}</h4>
          <ul>
            {tablero.pendientes.map((pedido) => (
              <li key={pedido.id}>{tarjeta(pedido)}</li>
            ))}
          </ul>
        </section>
      ) : null}
      <Kanban
        columnas={columnasDe(tablero)}
        items={items}
        onMove={alSoltar}
        etiqueta={(pedido) => `Pedido ${pedido.folio}`}
        quieta={(pedido) => enCurso === pedido.id || !pedido.mueve || pidiendo === pedido.id}
        atributosTarjeta={(pedido) => {
          const grupo = primeros.get(pedido.id);
          return { 'data-pedido': pedido.id, ...(grupo ? { 'data-grupo': grupo } : {}) };
        }}
        renderTarjeta={tarjeta}
        capa={capa}
      />
    </div>
  );
}
