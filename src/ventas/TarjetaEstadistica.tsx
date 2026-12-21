/**
 * Una tarjeta de estadística del periodo: una etiqueta, su cifra y, si hace falta, una línea de
 * detalle y una minigráfica. Es un grupo `dt` / `dd` de una lista de descripciones: un lector de
 * pantalla dice «Ingresos, $1,990.00» sin que nadie tenga que adivinar qué cifra es de qué.
 */
import { m } from 'motion/react';
import type { ReactNode } from 'react';
import { CURVA } from './movimiento';

interface TarjetaEstadisticaProps {
  etiqueta: string;
  valor: ReactNode;
  detalle?: ReactNode;
  grafica?: ReactNode;
  /** Su lugar en la fila: las tarjetas entran una tras otra, no todas a la vez. */
  indice: number;
}

export function TarjetaEstadistica({ etiqueta, valor, detalle, grafica, indice }: TarjetaEstadisticaProps): JSX.Element {
  return (
    <m.div
      className="flex min-w-0 flex-col gap-1 rounded-card border border-border bg-surface-1 p-4"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.28, ease: CURVA, delay: indice * 0.05 }}
    >
      <dt className="text-meta text-text-muted">{etiqueta}</dt>
      <dd className="break-words text-titulo font-semibold tabular-nums text-text">{valor}</dd>
      {detalle ? <dd className="text-meta tabular-nums text-text-muted">{detalle}</dd> : null}
      {grafica ? <dd className="mt-auto pt-2">{grafica}</dd> : null}
    </m.div>
  );
}
