/**
 * Las ventas en barras gruesas, redondas de las dos puntas: una por hora, por día, por semana, por mes,
 * por semestre o por año, según la temporalidad. La mejor va en rojo; la que todavía corre lleva
 * rayas; las demás, en gris. Una barra sin ventas deja una cápsula vacía, para que se vea
 * que existe, y una hora que no ha llegado apenas se marca.
 *
 * Cada barra es un botón: con el puntero, el dedo o el teclado enseña todo lo suyo, y Escape lo quita.
 * El grupo es una sola parada del tabulador; dentro se camina con las flechas, Inicio y Fin.
 *
 * Con muchas barras en un teléfono cada una es más angosta que un dedo: por eso el dedo se desliza de
 * una a otra y el detalle se queda al levantarlo, hasta que se toca en otra parte. El detalle tiene su
 * propia franja arriba de las barras, así no tapa ninguna y el puntero puede pasar por encima de él sin
 * que se vaya.
 */
import { m } from 'motion/react';
import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { formatearDinero, formatearPedidos, formatearVendido } from './formato';
import { POCAS_BARRAS, datosDe, escribirBreve, formatoDe, valorEn } from './medidas';
import { CURVA } from './movimiento';
import { TEMPORALIDADES, nombrarBarra, rotularBarra } from './temporalidad';
import type { Barra, Medida, Ventas } from './tipos';

interface BarrasDeVentasProps {
  ventas: Ventas;
  medida: Medida;
  id: string;
  /** Las clases que dicen dónde va en el tablero. */
  lugar: string;
}

/** Cuánto ocupa una cifra, y cuánto miden juntas las barras en un teléfono y en una pantalla grande. */
const ANCHO_DE_LA_CIFRA = 72;
const EN_UN_TELEFONO = 290;
const EN_GRANDE = 620;

/** Si la cifra de una barra cabe sobre ella sin caer encima de una vecina más alta. */
function cabeSuCifra(partes: ReadonlyArray<number>, lugar: number, ancho: number): boolean {
  const alcance = Math.ceil((ANCHO_DE_LA_CIFRA * partes.length) / ancho) - 1;
  return partes.every((parte, otro) => otro === lugar || Math.abs(otro - lugar) > alcance || parte <= partes[lugar]);
}

/** En un tablero angosto, la cifra de una barra de la orilla se alinea con ella para no salirse. */
function ladoDeLaCifra(lugar: number, cuantas: number): string {
  const centro = ((lugar + 0.5) / cuantas) * EN_UN_TELEFONO;
  const alCentro = 'left-1/2 -translate-x-1/2';
  if (centro < ANCHO_DE_LA_CIFRA / 2) return 'left-0 @2xl/tablero:left-1/2 @2xl/tablero:-translate-x-1/2';
  if (centro > EN_UN_TELEFONO - ANCHO_DE_LA_CIFRA / 2) {
    return 'right-0 @2xl/tablero:right-auto @2xl/tablero:left-1/2 @2xl/tablero:-translate-x-1/2';
  }
  return alCentro;
}

function separacion(cuantas: number): string {
  if (cuantas <= 8) return 'gap-2 @2xl/tablero:gap-3';
  return cuantas <= POCAS_BARRAS ? 'gap-1 @2xl/tablero:gap-2' : 'gap-0.5 @2xl/tablero:gap-1.5';
}

function loVendido(barra: Barra): string {
  return `${formatearDinero(barra.ingresos_mxn)} · ${formatearVendido(barra.kilos, barra.piezas)} · ${formatearPedidos(barra.pedidos)}`;
}

/**
 * La barra completa, arriba de su lugar. Se corre de sí mismo la misma parte que de la tarjeta (en la
 * primera barra casi nada, en la última casi todo), y así nunca se sale por ninguna orilla. Repite el
 * nombre de la barra, que ya lo dice a quien usa un lector de pantalla.
 */
function Detalle({ nombre, dice, lugar }: { nombre: string; dice: string; lugar: number }): JSX.Element {
  return (
    <span
      aria-hidden="true"
      data-detalle
      className="absolute top-0 z-10 flex w-max max-w-full flex-col gap-0.5 rounded-control bg-text px-3 py-1.5 text-meta leading-tight text-bg shadow-lg"
      style={{ left: `${lugar}%`, transform: `translateX(-${lugar}%)` }}
    >
      <span className="font-semibold">{nombre}</span>
      <span className="tabular-nums first-letter:uppercase">{dice}</span>
    </span>
  );
}

/**
 * Al tocar, el navegador amarra el dedo a la barra donde empezó y las demás no lo sienten. Soltarlo
 * deja que cada una se entere cuando el dedo le pasa encima.
 */
function soltarElDedo(evento: PointerEvent): void {
  const barra = evento.target as Element;
  if (barra.hasPointerCapture?.(evento.pointerId)) barra.releasePointerCapture(evento.pointerId);
}

export function BarrasDeVentas({ ventas, medida, id, lugar: sitio }: BarrasDeVentasProps): JSX.Element {
  const { por, serie, en_curso: enCurso } = ventas;
  const ultima = serie.length - 1;
  const [vista, setVista] = useState<number | null>(null);
  const [parada, setParada] = useState(enCurso ?? ultima);
  const botones = useRef<Array<HTMLButtonElement | null>>([]);
  const zona = useRef<HTMLDivElement>(null);
  const hayDetalle = vista !== null;

  // Lo que abrió el puntero no tiene el foco, así que Escape se escucha en toda la página; y en un
  // teléfono no hay un puntero que salga de la zona: el detalle se va al tocar en otra parte.
  useEffect(() => {
    if (!hayDetalle) return undefined;
    const alTeclear = (evento: globalThis.KeyboardEvent): void => {
      if (evento.key === 'Escape') setVista(null);
    };
    const alTocar = (evento: globalThis.Event): void => {
      if (!zona.current?.contains(evento.target as Node)) setVista(null);
    };
    document.addEventListener('keydown', alTeclear);
    document.addEventListener('pointerdown', alTocar);
    return () => {
      document.removeEventListener('keydown', alTeclear);
      document.removeEventListener('pointerdown', alTocar);
    };
  }, [hayDetalle]);

  const valores = serie.map((barra) => valorEn(barra, medida));
  const mayor = Math.max(...valores, 0);
  const partes = valores.map((valor) => (mayor > 0 ? valor / mayor : 0));
  const mejor = mayor > 0 ? valores.indexOf(mayor) : -1;
  const cadaCuantas = Math.ceil(serie.length / POCAS_BARRAS);
  // En un teléfono muy angosto de un mes solo cabe su inicial, y una inicial va en mayúscula.
  const letra = por === 'mes' ? 'uppercase @min-[22rem]/tablero:normal-case' : '';

  const porLlegar = (lugar: number): boolean => enCurso !== null && lugar > enCurso;
  const nombrar = (lugar: number): string => `${nombrarBarra(por, serie[lugar])}${lugar === enCurso ? ', hasta ahora' : ''}`;
  const decir = (lugar: number): string => (porLlegar(lugar) ? 'todavía no llega' : loVendido(serie[lugar]));

  const colorDe = (lugar: number): string => {
    if (porLlegar(lugar)) return 'min-h-1 bg-border-control/60';
    if (valores[lugar] <= 0) return 'rayado min-h-3 bg-surface-1';
    const rayas = lugar === enCurso ? 'rayado-claro ' : '';
    if (lugar === mejor) return `${rayas}min-h-3 bg-red`;
    return `${rayas}min-h-3 ${rayas ? 'bg-sand' : 'bg-chart-quiet'}`;
  };

  const caminar = (evento: KeyboardEvent, lugar: number): void => {
    const destinos: Partial<Record<string, number>> = { ArrowLeft: lugar - 1, ArrowRight: lugar + 1, Home: 0, End: ultima };
    const destino = destinos[evento.key];
    if (destino === undefined) return;
    evento.preventDefault();
    const nueva = Math.min(Math.max(destino, 0), ultima);
    setParada(nueva);
    botones.current[nueva]?.focus();
  };

  return (
    <section
      aria-labelledby={id}
      className={`flex min-w-0 flex-col gap-4 vidrio p-4 @4xl/tablero:p-6 ${sitio}`}
    >
      <header className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h3 id={id} className="text-titulo">{`${datosDe(medida).etiqueta} ${TEMPORALIDADES[por].cada}`}</h3>
        {mejor >= 0 ? (
          <p className="text-meta text-text-muted">
            {`${TEMPORALIDADES[por].mejor}: `}
            <span className="font-semibold text-text">{`${nombrarBarra(por, serie[mejor])}, ${formatoDe(medida)(mayor)}`}</span>
          </p>
        ) : null}
      </header>

      <div
        ref={zona}
        className="relative flex h-80 min-w-0 shrink-0 touch-pan-y touch-pinch-zoom @4xl/tablero:h-auto @4xl/tablero:min-h-80 @4xl/tablero:flex-1"
        onPointerDown={soltarElDedo}
        onPointerLeave={(evento) => {
          if (evento.pointerType !== 'touch') setVista(null);
        }}
        onPointerCancel={() => setVista(null)}
      >
        <ol role="list" className={`flex min-w-0 flex-1 ${separacion(serie.length)}`}>
          {serie.map((barra, lugar) => {
            const enGrande = lugar === mejor || (lugar === enCurso && valores[lugar] > 0 && cabeSuCifra(partes, lugar, EN_GRANDE));
            const enUnTelefono = lugar === mejor || cabeSuCifra(partes, lugar, EN_UN_TELEFONO);
            const rotulo = rotularBarra(por, barra, lugar === 0);
            return (
              <li
                key={barra.hora ?? barra.fecha}
                onPointerEnter={() => setVista(lugar)}
                className="flex min-w-0 flex-1 flex-col items-center gap-2 pt-12"
              >
                <button
                  type="button"
                  ref={(boton) => {
                    botones.current[lugar] = boton;
                  }}
                  tabIndex={lugar === parada ? 0 : -1}
                  aria-label={`${nombrar(lugar)}: ${decir(lugar)}`}
                  onFocus={() => {
                    setVista(lugar);
                    setParada(lugar);
                  }}
                  onBlur={() => setVista(null)}
                  onClick={() => setVista(lugar)}
                  onKeyDown={(evento) => caminar(evento, lugar)}
                  className={`relative min-h-0 w-full max-w-20 flex-1 rounded-control transition-opacity duration-160 ${vista === null || vista === lugar ? '' : 'opacity-45'}`}
                >
                  <m.span
                    aria-hidden="true"
                    data-parte={partes[lugar].toFixed(3)}
                    className={`absolute inset-x-0 bottom-0 rounded-pill ${colorDe(lugar)}`}
                    initial={{ height: '0%' }}
                    animate={{ height: `${partes[lugar] * 100}%` }}
                    transition={{ duration: 0.7, ease: CURVA, delay: lugar * Math.min(0.05, 0.4 / serie.length) }}
                  />
                  {enGrande ? (
                    <m.span
                      aria-hidden="true"
                      data-cifra
                      className={`absolute mb-1.5 whitespace-nowrap text-meta leading-5 font-semibold tabular-nums ${ladoDeLaCifra(lugar, serie.length)} ${enUnTelefono ? '' : 'hidden @2xl/tablero:block'} ${vista === null ? '' : 'invisible'}`}
                      style={{ bottom: `${partes[lugar] * 100}%` }}
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      transition={{ duration: 0.3, delay: 0.5 }}
                    >
                      {escribirBreve(medida, valores[lugar])}
                    </m.span>
                  ) : null}
                </button>
                <span
                  aria-hidden="true"
                  className={`flex h-9 flex-col items-center whitespace-nowrap text-meta leading-tight @2xl/tablero:h-5 @2xl/tablero:flex-row @2xl/tablero:gap-1 ${lugar === enCurso ? 'font-semibold text-text' : 'text-text-muted'}`}
                >
                  {((enCurso ?? ultima) - lugar) % cadaCuantas === 0 ? (
                    <>
                      <span className={`${letra}`}>
                        {rotulo.principal}
                        {rotulo.resto ? <span className="hidden @min-[22rem]/tablero:inline">{rotulo.resto}</span> : null}
                      </span>
                      {rotulo.segundo ? <span>{rotulo.segundo}</span> : null}
                    </>
                  ) : null}
                </span>
              </li>
            );
          })}
        </ol>
        {vista === null ? null : (
          <Detalle nombre={nombrar(vista)} dice={decir(vista)} lugar={((vista + 0.5) / serie.length) * 100} />
        )}
      </div>
    </section>
  );
}
