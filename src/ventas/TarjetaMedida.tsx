/**
 * Una tarjeta de estadística que también es un control: al elegirla, todo el tablero (las barras, el
 * mosaico, la lista) habla de esa medida. La elegida se llena de rojo; el relleno pasa de una a otra.
 *
 * Por dentro es un botón de radio nativo, así que las flechas del teclado y el lector de pantalla
 * funcionan sin nada más. Su nombre es lo que se lee en ella.
 */
import { m } from 'motion/react';
import { Cambio } from './Cambio';
import { Cifra } from './Cifra';
import { Flecha } from './Flecha';
import { POCAS_BARRAS } from './medidas';
import { CURVA } from './movimiento';
import type { Comparacion } from './temporalidad';

interface TarjetaMedidaProps {
  /** El nombre del grupo de radios. */
  grupo: string;
  etiqueta: string;
  valor: number;
  formato: (valor: number) => string;
  cambio: string | null;
  comparacion: Comparacion;
  /** El valor de cada barra del periodo, de la más antigua a la más reciente. */
  serie: number[];
  /** El lugar de la barra que se resalta: la que está en curso o la última. */
  resaltada: number;
  /** La clase con el tamaño de la cifra: la misma en las cuatro tarjetas (`tamanoDeCifras`). */
  tamano: string;
  elegida: boolean;
  alElegir: () => void;
  indice: number;
  reducido: boolean;
}

export function TarjetaMedida({
  grupo,
  etiqueta,
  valor,
  formato,
  cambio,
  comparacion,
  serie,
  resaltada,
  tamano,
  elegida,
  alElegir,
  indice,
  reducido
}: TarjetaMedidaProps): JSX.Element {
  const mayor = Math.max(...serie, 0);
  return (
    <m.label
      className={`relative isolate flex min-w-0 cursor-pointer flex-col gap-4 overflow-hidden vidrio p-4 transition-[background-color,scale] duration-160 ease-out-strong hover:bg-surface-3 active:scale-[0.985] has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-sand motion-reduce:transition-none @4xl/tablero:min-h-44 @4xl/tablero:p-5 ${elegida ? 'text-white' : 'text-text'}`}
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.36, ease: CURVA, delay: indice * 0.05 }}
    >
      <input
        className="sr-only"
        type="radio"
        name={grupo}
        value={etiqueta}
        checked={elegida}
        onChange={alElegir}
      />
      {elegida ? (
        <m.span
          aria-hidden="true"
          layoutId={`${grupo}-elegida`}
          transition={{ duration: 0.42, ease: CURVA }}
          className="tarjeta-roja absolute inset-0 z-[-1]"
        />
      ) : null}

      <span className="flex items-start justify-between gap-2">
        <span className="pt-1 text-ui font-medium">{etiqueta}</span>
        <span
          className={`grid size-8 shrink-0 place-items-center rounded-pill @4xl/tablero:size-10 ${elegida ? 'bg-white text-red' : 'border border-border-control text-text'}`}
        >
          <Flecha className="size-4 @4xl/tablero:size-5" />
        </span>
      </span>

      <span className="@container block">
        <span className={`block leading-none font-semibold tracking-[-0.035em] whitespace-nowrap ${tamano}`}>
          <Cifra valor={valor} formato={formato} reducido={reducido} />
        </span>
      </span>

      <span className="mt-auto flex items-end justify-between gap-3">
        <Cambio cambio={cambio} comparacion={comparacion} sobreRojo={elegida} />
        {serie.length <= POCAS_BARRAS ? (
          <span aria-hidden="true" className={`hidden h-12 shrink-0 items-end @5xl/tablero:flex ${serie.length > 8 ? 'gap-0.5' : 'gap-1'}`}>
            {serie.map((barra, lugar) => (
              <m.span
                key={lugar}
                className={`${serie.length > 8 ? 'w-1' : 'w-1.5'} rounded-full ${elegida ? (lugar === resaltada ? 'bg-white' : 'bg-white/45') : lugar === resaltada ? 'bg-sand' : 'bg-sand/35'}`}
                initial={{ height: '6%' }}
                animate={{ height: `${Math.max(mayor > 0 ? (barra / mayor) * 100 : 0, 6)}%` }}
                transition={{ duration: 0.6, ease: CURVA, delay: 0.1 + lugar * 0.03 }}
              />
            ))}
          </span>
        ) : null}
      </span>
    </m.label>
  );
}
