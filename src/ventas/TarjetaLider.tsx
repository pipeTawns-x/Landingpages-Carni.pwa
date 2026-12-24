/**
 * El corte que más vendió en la medida que se mira: su foto, su nombre y cuánto pesa. Al pie, el que
 * menos, que es la otra mitad de la pregunta.
 */
import { FotoCorte } from './FotoCorte';
import { Flecha } from './Flecha';
import { formatearCantidad, formatearPedidos, formatearPorcentaje } from './formato';
import { datosDe, formatoDe } from './medidas';
import type { Fila } from './ranking';
import type { Medida } from './tipos';

interface TarjetaLiderProps {
  /** El que más vendió. */
  mayor: Fila;
  /** El que menos; no se dibuja si solo hubo uno. */
  menor: Fila | null;
  medida: Medida;
  id: string;
}

export function TarjetaLider({ mayor: { corte }, menor, medida, id }: TarjetaLiderProps): JSX.Element {
  const parte = corte.participacion[medida];
  return (
    <section
      aria-labelledby={id}
      className="flex min-w-0 flex-col gap-4 tarjeta-arena rounded-[1.5rem] p-4 text-bg @4xl/tablero:col-span-4 @4xl/tablero:p-5"
    >
      <div className="flex items-start justify-between gap-2">
        <h3 id={id} className="pt-1 font-sans text-ui font-semibold">
          El que más se vende
        </h3>
        <a
          href={corte.url}
          aria-label={`Ver ${corte.nombre}`}
          className="grid size-11 shrink-0 place-items-center rounded-pill bg-bg text-sand transition-[scale] duration-160 ease-out-strong active:scale-[0.94] focus-visible:outline-bg motion-reduce:transition-none"
        >
          <Flecha className="size-5" />
        </a>
      </div>
      <FotoCorte key={corte.id} foto={corte.foto} nombre={corte.nombre} className="h-48 w-full rounded-2xl @4xl/tablero:h-0 @4xl/tablero:min-h-44 @4xl/tablero:flex-1" />
      <div className="flex items-end justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <p className="font-display text-[1.75rem] font-medium leading-[1.05] text-balance">{corte.nombre}</p>
          <p className="text-meta tabular-nums">{`${formatearCantidad(corte)} · ${formatearPedidos(corte.pedidos)}`}</p>
        </div>
        {parte !== null ? (
          <p className="shrink-0 text-right">
            <span className="block text-[2rem] font-semibold leading-none tracking-[-0.03em]">{formatearPorcentaje(parte)}</span>
            <span className="text-meta">{datosDe(medida).de}</span>
          </p>
        ) : null}
      </div>
      {menor ? (
        <p className="flex items-baseline justify-between gap-3 border-t border-bg/20 pt-3 text-meta">
          <span className="min-w-0">
            {'El que menos: '}
            <a href={menor.corte.url} className="font-semibold underline decoration-bg/40 underline-offset-4 hover:decoration-bg focus-visible:outline-bg">
              {menor.corte.nombre}
            </a>
          </span>
          <span className="shrink-0 font-semibold tabular-nums">{formatoDe(medida)(menor.valor)}</span>
        </p>
      ) : null}
    </section>
  );
}
