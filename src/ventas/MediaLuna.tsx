/**
 * Por dónde llegaron las ventas, en media luna: un arco grueso con un tramo por canal. Al centro, el
 * que más vendió. La lista de abajo dice el nombre, la cifra y la parte de cada uno.
 */
import { m } from 'motion/react';
import { colorDeCanal } from './colores';
import { formatearPorcentaje } from './formato';
import { formatoDe, valorEn } from './medidas';
import { CURVA } from './movimiento';
import { Titulo } from './Titulo';
import type { Medida, Ventas } from './tipos';

const ARCO = 'M24 112 A86 86 0 0 1 196 112';
const GROSOR = 34;

interface MediaLunaProps {
  ventas: Ventas;
  medida: Medida;
  id: string;
  /** Las clases que dicen dónde va en el tablero. */
  lugar: string;
}

export function MediaLuna({ ventas, medida, id, lugar }: MediaLunaProps): JSX.Element {
  const escribir = formatoDe(medida);
  let recorrido = 0;
  const tramos = ventas.canales
    .map((canal) => ({ canal, parte: Number(canal.participacion[medida] ?? 0) }))
    .filter((tramo) => tramo.parte > 0)
    .sort((a, b) => b.parte - a.parte)
    .map((tramo) => {
      const inicio = recorrido;
      recorrido += tramo.parte;
      return { ...tramo, inicio };
    });
  const primero = tramos[0];

  return (
    <section
      aria-labelledby={id}
      className={`flex min-w-0 flex-col gap-4 vidrio p-4 @4xl/tablero:p-6 ${lugar}`}
    >
      <Titulo id={id} corto="Canales">
        ¿Por dónde te compran?
      </Titulo>
      <div aria-hidden="true" className="relative m-auto w-full max-w-88 @4xl/tablero:max-w-104">
        <svg viewBox="0 0 220 132" className="block w-full">
          <path d={ARCO} fill="none" stroke="var(--color-surface-3)" strokeWidth={GROSOR} strokeLinecap="round" />
          {/* Del último al primero: así la punta redonda de cada tramo queda encima del que sigue. */}
          {[...tramos].reverse().map(({ canal, parte, inicio }) => (
            <g key={canal.canal}>
              <path
                d={ARCO}
                fill="none"
                pathLength={100}
                stroke="var(--color-surface-2)"
                strokeWidth={GROSOR + 6}
                strokeLinecap="round"
                strokeDasharray={`${parte} 200`}
                strokeDashoffset={-inicio}
              />
              <m.path
                d={ARCO}
                fill="none"
                pathLength={100}
                stroke={colorDeCanal(canal.canal)}
                strokeWidth={GROSOR}
                strokeLinecap="round"
                strokeDashoffset={-inicio}
                initial={{ strokeDasharray: '0 200' }}
                animate={{ strokeDasharray: `${parte} 200` }}
                transition={{ duration: 0.8, ease: CURVA }}
              />
            </g>
          ))}
        </svg>
        {primero ? (
          <p className="absolute inset-x-0 bottom-1 flex flex-col items-center">
            <span className="text-[2.75rem] font-semibold leading-none @4xl/tablero:text-[3.25rem] tracking-[-0.035em]">{`${Math.round(primero.parte)} %`}</span>
            <span className="text-meta text-text-muted">{primero.canal.nombre}</span>
          </p>
        ) : null}
      </div>
      <ul role="list" className="flex flex-col gap-2">
        {tramos.map(({ canal }) => (
          <li key={canal.canal} className="flex items-center gap-3 text-ui">
            <svg viewBox="0 0 12 12" aria-hidden="true" className="size-3 shrink-0">
              <circle cx="6" cy="6" r="6" fill={colorDeCanal(canal.canal)} />
            </svg>
            <span className="min-w-0 flex-1">{canal.nombre}</span>
            <span className="tabular-nums text-text-muted">{escribir(valorEn(canal, medida))}</span>
            <span className="w-16 text-right font-semibold tabular-nums">
              {formatearPorcentaje(canal.participacion[medida] ?? '0.0')}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
