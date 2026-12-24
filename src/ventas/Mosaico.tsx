/**
 * Cuánto pesa cada corte: un mosaico que se divide en losetas del tamaño de lo que vendió cada uno.
 * Al cambiar de medida o de periodo las losetas se reacomodan. Los cinco primeros tienen la suya
 * —cuatro en un lugar angosto, para que quepan los nombres— y los demás comparten una, con rayas, que
 * dice cuántos son.
 */
import { m } from 'motion/react';
import { usarCaja } from './caja';
import { TINTA_COMUN, type Tinta } from './colores';
import { formatearCantidad, formatearPedidos } from './formato';
import { datosDe } from './medidas';
import { repartir } from './reparto';
import { CURVA } from './movimiento';
import { Titulo } from './Titulo';
import type { Fila } from './ranking';
import type { Medida } from './tipos';

const CON_LOSETA = 5;
const CON_LOSETA_EN_ANGOSTO = 4;
/** El ancho, en píxeles, desde el que caben cinco losetas con su nombre. */
const ANCHO_PARA_CINCO = 480;

interface MosaicoProps {
  /** Los cortes de la medida, del que más al que menos. */
  filas: Fila[];
  medida: Medida;
  tintas: ReadonlyMap<number, Tinta>;
  senalado: number | null;
  alSenalar: (corte: number | null) => void;
  id: string;
  /** Cuánto tiempo cubre: «7 días». */
  duracion: string;
  /** A dónde lleva la loseta de los demás cortes, si la lista completa no está aquí mismo, abajo. */
  verTodos?: string;
  /** Las clases que dicen dónde va en el tablero. */
  lugar: string;
}

interface Loseta {
  clave: string;
  corte: number | null;
  nombre: string;
  detalle: string;
  url: string | null;
  parte: number;
  tinta: Tinta;
}

/** Las losetas: los primeros cortes y, si quedan más, una para todos los demás. */
function armarLosetas(
  filas: Fila[],
  medida: Medida,
  tintas: ReadonlyMap<number, Tinta>,
  conLoseta: number,
  verTodos?: string
): Loseta[] {
  const cuantos = filas.length > conLoseta + 1 ? conLoseta : filas.length;
  const losetas: Loseta[] = filas.slice(0, cuantos).map(({ corte }) => ({
    clave: String(corte.id),
    corte: corte.id,
    nombre: corte.nombre,
    detalle: `${formatearCantidad(corte)} · ${formatearPedidos(corte.pedidos)}`,
    url: corte.url,
    parte: Number(corte.participacion[medida] ?? 0),
    tinta: tintas.get(corte.id) ?? TINTA_COMUN
  }));
  const demas = filas.slice(cuantos);
  if (demas.length > 0) {
    losetas.push({
      clave: 'demas',
      corte: null,
      nombre: `Otros ${demas.length} cortes`,
      detalle: verTodos ? 'Ver todos' : 'En la lista de abajo',
      url: verTodos ?? null,
      parte: demas.reduce((suma, { corte }) => suma + Number(corte.participacion[medida] ?? 0), 0),
      tinta: { relleno: 'rayado bg-surface-1', texto: 'text-text' }
    });
  }
  return losetas.filter((loseta) => loseta.parte > 0);
}

export function Mosaico({ filas, medida, tintas, senalado, alSenalar, id, duracion, verTodos, lugar: sitio }: MosaicoProps): JSX.Element {
  const [caja, { ancho, alto }] = usarCaja<HTMLOListElement>({ ancho: 620, alto: 380 });
  const losetas = armarLosetas(filas, medida, tintas, ancho < ANCHO_PARA_CINCO ? CON_LOSETA_EN_ANGOSTO : CON_LOSETA, verTodos);
  const lugares = repartir(
    losetas.map((loseta) => loseta.parte),
    ancho,
    alto
  );

  return (
    <section
      aria-labelledby={id}
      className={`flex min-w-0 flex-col gap-4 vidrio p-4 @4xl/tablero:p-6 ${sitio}`}
    >
      <header className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 @4xl/tablero:min-h-13">
        <Titulo id={id} corto="Cortes">
          Cuánto pesa cada corte
        </Titulo>
        <p className="text-meta text-text-muted">{`Parte ${datosDe(medida).de} · ${duracion}`}</p>
      </header>
      <div className="flex min-w-0 flex-1 flex-col rounded-[1.25rem] bg-bg p-2">
        <ol ref={caja} role="list" className="relative h-[24rem] min-w-0 @4xl/tablero:h-auto @4xl/tablero:min-h-[23rem] @4xl/tablero:flex-1">
          {losetas.map((loseta, lugar) => {
            const { izquierda, arriba, ancho: largo, alto: altura } = lugares[lugar];
            const Pieza = loseta.url ? 'a' : 'div';
            const apagada = senalado !== null && senalado !== loseta.corte;
            return (
              <m.li
                key={loseta.clave}
                data-senalado={senalado !== null && senalado === loseta.corte}
                className="absolute p-px"
                initial={{ left: '0%', top: '0%', width: '100%', height: '100%', opacity: 0 }}
                animate={{ left: `${izquierda}%`, top: `${arriba}%`, width: `${largo}%`, height: `${altura}%`, opacity: 1 }}
                transition={{ duration: 0.7, ease: CURVA, delay: lugar * 0.04 }}
              >
                <Pieza
                  {...(loseta.url ? { href: loseta.url } : {})}
                  onPointerEnter={() => alSenalar(loseta.corte)}
                  onPointerLeave={() => alSenalar(null)}
                  onFocus={() => alSenalar(loseta.corte)}
                  onBlur={() => alSenalar(null)}
                  className={`block size-full overflow-hidden rounded-lg [container-type:size] transition-opacity duration-160 focus-visible:-outline-offset-4 focus-visible:outline-current ${loseta.tinta.relleno} ${loseta.tinta.texto} ${apagada ? 'opacity-40' : ''}`}
                >
                  {/* En una loseta bajita la cifra y el nombre van en un renglón, no encimados. */}
                  <span className="flex size-full flex-col justify-between p-3 @4xl/tablero:p-4 [@container(max-height:5.5rem)]:flex-row [@container(max-height:5.5rem)]:items-center [@container(max-height:5.5rem)]:justify-start [@container(max-height:5.5rem)]:gap-3 [@container(max-height:5.5rem)]:py-1">
                    <span className="flex shrink-0 items-start text-[clamp(1.5rem,24cqmin,3.75rem)] leading-[0.9] font-semibold tracking-[-0.04em]">
                      {Math.round(loseta.parte)}
                      <span className="ml-[0.1em] text-[0.5em] leading-none tracking-normal">%</span>
                    </span>
                    <span className="flex min-w-0 flex-col">
                      <span className="line-clamp-2 text-ui leading-tight font-semibold">{loseta.nombre}</span>
                      <span className="truncate text-meta tabular-nums [@container(max-height:7rem)]:hidden [@container(max-width:11.25rem)]:hidden">
                        {loseta.detalle}
                      </span>
                    </span>
                  </span>
                </Pieza>
              </m.li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
