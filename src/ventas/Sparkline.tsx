/**
 * La minigráfica de una tarjeta: una línea con el valor de cada día del periodo. Los valores son los
 * de la serie que sumó el servidor; aquí solo se dibujan. Sin al menos dos días o sin ninguna venta
 * no hay línea que enseñar, y no se dibuja nada.
 */
import { m } from 'motion/react';
import { formatearFecha } from './formato';
import { CURVA } from './movimiento';

const ANCHO = 120;
const ALTO = 32;
const MARGEN = 3;

interface SparklineProps {
  /** Qué mide, para el lector de pantalla: «Ingresos». */
  etiqueta: string;
  /** Un valor por día, del más antiguo al más reciente. */
  valores: number[];
  desde: string;
  hasta: string;
  retraso?: number;
}

function trazar(valores: number[]): { linea: string; area: string } {
  const maximo = Math.max(...valores);
  const paso = ANCHO / (valores.length - 1);
  const linea = valores
    .map((valor, indice) => {
      const y = ALTO - MARGEN - (valor / maximo) * (ALTO - 2 * MARGEN);
      return `${indice === 0 ? 'M' : 'L'}${(indice * paso).toFixed(2)} ${y.toFixed(2)}`;
    })
    .join(' ');
  return { linea, area: `${linea} L${ANCHO} ${ALTO} L0 ${ALTO} Z` };
}

export function Sparkline({ etiqueta, valores, desde, hasta, retraso = 0 }: SparklineProps): JSX.Element | null {
  if (valores.length < 2 || !valores.some((valor) => valor > 0)) return null;
  const { linea, area } = trazar(valores);

  return (
    <m.svg
      role="img"
      aria-label={`${etiqueta} por día, del ${formatearFecha(desde)} al ${formatearFecha(hasta)}`}
      viewBox={`0 0 ${ANCHO} ${ALTO}`}
      preserveAspectRatio="none"
      className="block h-8 w-full text-sand"
      initial={{ opacity: 0, y: 4 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, ease: CURVA, delay: retraso }}
    >
      <path d={area} fill="currentColor" fillOpacity={0.14} />
      <path
        d={linea}
        fill="none"
        stroke="currentColor"
        strokeWidth={1.6}
        strokeLinejoin="round"
        strokeLinecap="round"
        vectorEffect="non-scaling-stroke"
      />
    </m.svg>
  );
}
