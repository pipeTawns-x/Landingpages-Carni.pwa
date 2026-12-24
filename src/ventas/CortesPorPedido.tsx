/**
 * En cuántos pedidos va cada corte. Toma el lugar del mosaico cuando se miran los pedidos: un pedido
 * lleva varios cortes, así que las partes suman más de cien y un mosaico, que reparte un todo,
 * mentiría. Aquí cada barra se mide sola, contra todos los pedidos del periodo.
 */
import { m } from 'motion/react';
import { TINTA_COMUN, type Tinta } from './colores';
import { formatearPedidos } from './formato';
import { CURVA } from './movimiento';
import { Titulo } from './Titulo';
import type { Fila } from './ranking';

const A_LA_VISTA = 6;

interface CortesPorPedidoProps {
  /** Los cortes, del que va en más pedidos al que va en menos. */
  filas: Fila[];
  /** Todos los pedidos del periodo. */
  pedidos: number;
  tintas: ReadonlyMap<number, Tinta>;
  id: string;
  /** Las clases que dicen dónde va en el tablero. */
  lugar: string;
}

export function CortesPorPedido({ filas, pedidos, tintas, id, lugar: sitio }: CortesPorPedidoProps): JSX.Element {
  return (
    <section
      aria-labelledby={id}
      className={`flex min-w-0 flex-col gap-4 vidrio p-4 @4xl/tablero:p-6 ${sitio}`}
    >
      <header className="flex flex-col gap-1">
        <Titulo id={id} corto="Cortes">
          En cuántos pedidos va cada corte
        </Titulo>
        <p className="text-meta text-text-muted">Un pedido lleva varios cortes: por eso no suman 100 %.</p>
      </header>
      <ol role="list" className="flex flex-1 flex-col justify-between gap-3">
        {filas.slice(0, A_LA_VISTA).map(({ corte }, lugar) => {
          const parte = Number(corte.participacion.pedidos ?? 0);
          return (
            <li key={corte.id} className="flex flex-col gap-1.5">
              <p className="flex items-baseline gap-3">
                <a href={corte.url} className="min-w-0 flex-1 truncate font-semibold decoration-sand underline-offset-4 hover:underline">
                  {corte.nombre}
                </a>
                <span className="text-titulo leading-none font-semibold tabular-nums">{`${Math.round(parte)} %`}</span>
                <span className="w-28 text-right text-meta tabular-nums text-text-muted">{`${corte.pedidos} de ${formatearPedidos(pedidos)}`}</span>
              </p>
              <span aria-hidden="true" className="rayado block h-6 overflow-hidden rounded-pill bg-surface-1">
                <m.span
                  className={`block h-full min-w-3 rounded-pill ${(tintas.get(corte.id) ?? TINTA_COMUN).relleno}`}
                  initial={{ width: '0%' }}
                  animate={{ width: `${parte}%` }}
                  transition={{ duration: 0.7, ease: CURVA, delay: lugar * 0.04 }}
                />
              </span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
