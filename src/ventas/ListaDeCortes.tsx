/**
 * Todos los cortes en orden, cada uno con su foto, su cifra y una barra gruesa del color de su
 * loseta. Señalar uno (con el puntero o al llegar con el teclado) lo resalta también en el mosaico.
 */
import { m } from 'motion/react';
import { TINTA_COMUN, type Tinta } from './colores';
import { FotoCorte } from './FotoCorte';
import { formatearCantidad, formatearPedidos, formatearPorcentaje } from './formato';
import { formatoDe } from './medidas';
import { CURVA } from './movimiento';
import type { Fila } from './ranking';
import type { Medida } from './tipos';

interface ListaDeCortesProps {
  filas: Fila[];
  medida: Medida;
  tintas: ReadonlyMap<number, Tinta>;
  senalado: number | null;
  alSenalar: (corte: number | null) => void;
  id: string;
  /** El título que la nombra. */
  titulo: string;
  /** En el Inicio va en una sola columna, junto al mosaico. */
  unaColumna?: boolean;
}

export function ListaDeCortes({
  filas,
  medida,
  tintas,
  senalado,
  alSenalar,
  id,
  titulo,
  unaColumna = false
}: ListaDeCortesProps): JSX.Element {
  const escribir = formatoDe(medida);
  // Los cinco del Inicio empiezan donde su título; una lista larga lleva lugares de dos cifras.
  const columnas = unaColumna ? '-mx-2' : '@4xl/tablero:grid-cols-2';
  const lugares = unaColumna ? 'w-3' : 'w-5 text-right';
  return (
    <ol role="list" id={id} aria-labelledby={titulo} className={`grid gap-x-8 gap-y-1 ${columnas}`}>
      {filas.map(({ corte, valor, fraccion }, lugar) => {
        const parte = corte.participacion[medida];
        const detalle = [
          medida === 'kilos' || medida === 'piezas' ? null : formatearCantidad(corte),
          medida === 'pedidos' ? null : formatearPedidos(corte.pedidos),
          parte === null ? null : formatearPorcentaje(parte)
        ].filter((texto) => texto !== null);
        return (
          <m.li
            key={corte.id}
            layout="position"
            transition={{ duration: 0.4, ease: CURVA }}
            data-senalado={senalado === corte.id}
            onPointerEnter={() => alSenalar(corte.id)}
            onPointerLeave={() => alSenalar(null)}
            className={`relative flex min-w-0 items-center gap-3 rounded-2xl p-2 transition-colors duration-160 ${senalado === corte.id ? 'bg-surface-3' : ''}`}
          >
            <span aria-hidden="true" className={`shrink-0 text-ui tabular-nums text-text-muted ${lugares}`}>
              {lugar + 1}
            </span>
            <FotoCorte foto={corte.foto} nombre={corte.nombre} className="size-14 shrink-0 rounded-control" />
            <div className="flex min-w-0 flex-1 flex-col gap-1.5">
              <p className="flex items-baseline justify-between gap-3">
                <a
                  href={corte.url}
                  onFocus={() => alSenalar(corte.id)}
                  onBlur={() => alSenalar(null)}
                  className="min-w-0 leading-snug font-semibold text-balance decoration-sand underline-offset-4 after:absolute after:inset-0 after:rounded-2xl hover:underline"
                >
                  {corte.nombre}
                </a>
                <span className="shrink-0 font-semibold tabular-nums">{escribir(valor)}</span>
              </p>
              <span aria-hidden="true" className="rayado block h-3.5 overflow-hidden rounded-pill bg-surface-1">
                <m.span
                  data-parte={fraccion.toFixed(3)}
                  className={`block h-full rounded-pill ${(tintas.get(corte.id) ?? TINTA_COMUN).relleno}`}
                  initial={{ width: '0%' }}
                  animate={{ width: `${fraccion * 100}%` }}
                  transition={{ duration: 0.7, ease: CURVA, delay: lugar * 0.03 }}
                />
              </span>
              <p className="text-meta tabular-nums text-text-muted">{detalle.join(' · ')}</p>
            </div>
          </m.li>
        );
      })}
    </ol>
  );
}
