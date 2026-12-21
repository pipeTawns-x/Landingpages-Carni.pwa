/**
 * La tarjeta de un corte en el ranking: su lugar, su nombre, lo que vendió en la medida elegida y
 * una barra contra el mejor corte. Con el cursor encima o con el foco del teclado enseña además qué
 * parte del periodo es; un lector de pantalla lee esa misma frase como la descripción de la tarjeta.
 *
 * La tarjeta no es un botón (no hace nada al tocarla), pero sí se enfoca: así el teclado y el
 * lector de pantalla recorren los cortes uno por uno, igual que el cursor. Las cifras son las del
 * servidor; aquí solo se escriben.
 */
import { m } from 'motion/react';
import { useId, useState } from 'react';
import {
  formatearDinero,
  formatearKilos,
  formatearPedidos,
  formatearPiezas,
  formatearPorcentaje
} from './formato';
import { CURVA } from './movimiento';
import type { Fila } from './ranking';
import type { Corte, Medida } from './tipos';

/** «el 43.2 % de los ingresos del periodo»: de qué es la parte que cuenta cada medida. */
const DE_LA_MEDIDA: Record<Medida, string> = {
  kilos: 'de los kilos',
  piezas: 'de las piezas',
  ingresos: 'de los ingresos',
  pedidos: 'de los pedidos'
};

const ORDEN_DE_MEDIDAS: ReadonlyArray<Medida> = ['kilos', 'piezas', 'ingresos', 'pedidos'];

/** Cada medida del corte ya escrita, o null si el corte no la tiene (kilos de un corte por pieza). */
function escribirMedidas(corte: Corte): Record<Medida, string | null> {
  return {
    kilos: corte.kilos !== null ? formatearKilos(corte.kilos) : null,
    piezas: corte.piezas !== null ? formatearPiezas(corte.piezas) : null,
    ingresos: formatearDinero(corte.ingresos_mxn),
    pedidos: formatearPedidos(corte.pedidos)
  };
}

interface TarjetaCorteProps {
  fila: Fila;
  /** Su lugar en la lista que se ve, desde 1. */
  posicion: number;
  medida: Medida;
  /** El corte que más vendió en esta medida: su barra va en rojo. */
  esLider: boolean;
}

export function TarjetaCorte({ fila, posicion, medida, esLider }: TarjetaCorteProps): JSX.Element {
  const id = useId();
  const [conCursor, setConCursor] = useState(false);
  const [conFoco, setConFoco] = useState(false);
  const activa = conCursor || conFoco;

  const { corte, fraccion } = fila;
  const escritas = escribirMedidas(corte);
  const principal = escritas[medida] ?? '';
  // Las otras medidas del corte, para ver de un vistazo lo que no se está ordenando.
  const demas = ORDEN_DE_MEDIDAS.filter((otra) => otra !== medida)
    .map((otra) => escritas[otra])
    .filter((texto): texto is string => texto !== null);
  const parte = corte.participacion[medida];
  const descripcion = parte !== null ? `${formatearPorcentaje(parte)} ${DE_LA_MEDIDA[medida]} del periodo` : null;
  const retraso = Math.min(posicion - 1, 8) * 0.04;

  return (
    <m.li
      layout="position"
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0, transition: { duration: 0.28, ease: CURVA, delay: retraso } }}
      transition={{ layout: { duration: 0.32, ease: CURVA } }}
    >
      <article
        tabIndex={0}
        aria-labelledby={`${id}-nombre`}
        aria-describedby={descripcion !== null ? `${id}-parte` : undefined}
        data-activo={activa ? 'true' : 'false'}
        data-fraccion={fraccion.toFixed(4)}
        onPointerEnter={(evento) => {
          // Un toque emula el cursor y lo deja pegado: solo el ratón y el lápiz cuentan.
          if (evento.pointerType !== 'touch') setConCursor(true);
        }}
        onPointerLeave={() => setConCursor(false)}
        onFocus={() => setConFoco(true)}
        onBlur={() => setConFoco(false)}
        className="group flex h-full min-w-0 flex-col gap-3 rounded-card border border-border bg-surface-2 p-4 transition-[background-color,border-color] duration-160 ease-out-strong data-[activo=true]:border-border-control data-[activo=true]:bg-surface-3 motion-reduce:transition-none"
      >
        <div className="flex items-baseline justify-between gap-3">
          <div className="flex min-w-0 items-baseline gap-2">
            <span aria-hidden="true" className="text-meta tabular-nums text-text-muted">
              {posicion}
            </span>
            <h4 id={`${id}-nombre`} className="min-w-0 break-words text-ui font-semibold text-text">
              {corte.nombre}
            </h4>
          </div>
          <span className="whitespace-nowrap text-ui font-semibold tabular-nums text-text">{principal}</span>
        </div>

        <div aria-hidden="true" className="h-2 overflow-hidden rounded-control bg-bg">
          <m.div
            className={`h-full ${esLider ? 'bg-red' : 'bg-sand'}`}
            // La barra crece desde la izquierda, no desde el centro.
            style={{ originX: 0 }}
            initial={{ scaleX: 0 }}
            animate={{ scaleX: fraccion }}
            transition={{ duration: 0.5, ease: CURVA, delay: retraso }}
          />
        </div>

        <div className="flex items-center justify-between gap-3 text-meta tabular-nums text-text-muted">
          <span>{demas.join(' · ')}</span>
          {parte !== null ? (
            <span
              aria-hidden="true"
              className="font-semibold text-sand opacity-0 transition-opacity duration-160 ease-out-strong group-data-[activo=true]:opacity-100 motion-reduce:transition-none"
            >
              {formatearPorcentaje(parte)}
            </span>
          ) : null}
        </div>

        {descripcion !== null ? (
          <p id={`${id}-parte`} className="sr-only">
            {descripcion}
          </p>
        ) : null}
      </article>
    </m.li>
  );
}
