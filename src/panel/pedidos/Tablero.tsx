import { useEffect, useRef, useState } from 'react';
import { cn } from '../comun/cn';
import { Kanban } from './Kanban';
import { TarjetaPedido } from './TarjetaPedido';
import { moverPedido as moverPedidoReal, type ResultadoMovimiento } from './moverPedido';
import { ESTADOS, type DatosTablero, type Estado, type Pedido } from './tipos';

type PorEstado = Record<string, Pedido[]>;
type Aviso = { texto: string; error: boolean };

const AVISO_MS = 6000;

interface Props {
  datos: DatosTablero;
  /** The call to the server; a test swaps it for a double. */
  mover?: typeof moverPedidoReal;
}

function inicial(datos: DatosTablero): PorEstado {
  const columnas: PorEstado = Object.fromEntries(ESTADOS.map((estado) => [estado, []]));
  for (const columna of datos.columns) columnas[columna.status] = columna.orders;
  return columnas;
}

function sacar(columnas: PorEstado, id: string): PorEstado {
  return Object.fromEntries(Object.entries(columnas).map(([clave, lista]) => [clave, lista.filter((p) => p.id !== id)]));
}

function poner(columnas: PorEstado, pedido: Pedido, estado: string, indice: number): PorEstado {
  const lista = columnas[estado] ?? [];
  const lugar = Math.min(Math.max(indice, 0), lista.length);
  return { ...columnas, [estado]: [...lista.slice(0, lugar), { ...pedido, status: estado as Estado }, ...lista.slice(lugar)] };
}

/** The orders board: five stages that fit the screen whole, cards you drag or move with a button. */
export function Tablero({ datos, mover = moverPedidoReal }: Props) {
  const [columnas, setColumnas] = useState<PorEstado>(() => inicial(datos));
  const [aviso, setAviso] = useState<Aviso | null>(null);
  const [enCurso, setEnCurso] = useState<ReadonlySet<string>>(new Set());
  const columnasRef = useRef(columnas);
  columnasRef.current = columnas;
  const pendientes = useRef(new Set<string>());

  const titulos = Object.fromEntries(datos.columns.map((columna) => [columna.status, columna.label]));
  const encabezados = datos.columns.map((columna) => ({
    id: columna.status,
    titulo: columna.label,
    corto: columna.short
  }));

  // A move that went well says so and leaves; a refused one stays until the next move.
  useEffect(() => {
    if (!aviso || aviso.error) return undefined;
    const reloj = window.setTimeout(() => setAviso(null), AVISO_MS);
    return () => window.clearTimeout(reloj);
  }, [aviso]);

  /** The card is already (or is put) in its new column; the server decides if it stays there. */
  async function enviar(pedido: Pedido, destino: Estado, origen: { columna: string; indice: number }) {
    if (pendientes.current.has(pedido.id)) return;
    pendientes.current.add(pedido.id);
    setEnCurso((previo) => new Set(previo).add(pedido.id));
    setAviso(null);
    let resultado: ResultadoMovimiento;
    try {
      resultado = await mover(pedido, destino, datos.csrfToken, datos.boardUrl);
    } catch {
      resultado = { ok: false, razon: 'No se pudo mover el pedido. Intenta de nuevo.' };
    }
    if (resultado.ok) {
      // The stage just changed: the time in it starts over.
      setColumnas((actual) =>
        Object.fromEntries(
          Object.entries(actual).map(([clave, lista]) => [
            clave,
            lista.map((p) => (p.id === pedido.id ? { ...p, stageAgo: 'unos segundos' } : p))
          ])
        )
      );
      setAviso({ texto: `Pedido de ${pedido.customer}: ahora en ${titulos[destino]}.`, error: false });
    } else {
      setColumnas((actual) => poner(sacar(actual, pedido.id), pedido, origen.columna, origen.indice));
      setAviso({ texto: resultado.razon, error: true });
    }
    pendientes.current.delete(pedido.id);
    setEnCurso((previo) => {
      const siguiente = new Set(previo);
      siguiente.delete(pedido.id);
      return siguiente;
    });
  }

  function indiceDe(actual: PorEstado, id: string, estado: string): number {
    const indice = (actual[estado] ?? []).findIndex((pedido) => pedido.id === id);
    return indice < 0 ? 0 : indice;
  }

  /** Dropped on another column: the kanban already shows it there, so only the server is asked. */
  function alMoverArrastrando(columnaOrigen: string, indiceOrigen: number, columnaDestino: string, indiceDestino: number) {
    const pedido = columnasRef.current[columnaOrigen]?.[indiceOrigen];
    if (!pedido || pendientes.current.has(pedido.id)) return;
    setColumnas((actual) => poner(sacar(actual, pedido.id), pedido, columnaDestino, indiceDestino));
    void enviar(pedido, columnaDestino as Estado, { columna: columnaOrigen, indice: indiceOrigen });
  }

  function alPulsarBoton(pedido: Pedido, destino: Estado) {
    const origen = { columna: pedido.status, indice: indiceDe(columnasRef.current, pedido.id, pedido.status) };
    setColumnas((actual) => poner(sacar(actual, pedido.id), pedido, destino, 0));
    void enviar(pedido, destino, origen);
  }

  return (
    <>
      <div
        role="status"
        aria-live="polite"
        data-board-notice
        className={aviso ? cn('aviso-tablero', aviso.error && 'aviso-tablero--error') : 'sr-only'}
      >
        {aviso?.texto}
      </div>
      <Kanban
        columnas={encabezados}
        items={columnas}
        onMove={alMoverArrastrando}
        etiqueta={(pedido) => `Pedido de ${pedido.customer}`}
        quieta={(pedido) => enCurso.has(pedido.id)}
        atributosTarjeta={(pedido) => ({
          'data-order-card': pedido.id,
          'data-order-status': pedido.status,
          ...(pedido.secondBatch ? { 'data-second-lot': '' } : {})
        })}
        renderTarjeta={(pedido) => (
          <TarjetaPedido
            pedido={pedido}
            movimientos={datos.flow[pedido.deliveryType][pedido.status] ?? []}
            onMover={alPulsarBoton}
            bloqueado={enCurso.has(pedido.id)}
          />
        )}
      />
    </>
  );
}
