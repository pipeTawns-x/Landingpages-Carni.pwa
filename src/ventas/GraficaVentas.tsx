/**
 * «¿Qué cortes se venden más?»: las tarjetas de estadísticas del periodo y el ranking de cortes.
 *
 * La isla le pide los datos al servidor con un GET de Ajax a la misma dirección de la página (en la
 * pestaña de red de las herramientas del navegador se ven la petición y su respuesta en JSON) y los
 * dibuja. No suma nada: todo total, participación y serie por día ya viene sumado por el servidor
 * con Decimal; aquí solo se ordena, se mide una barra contra otra y se escriben los números.
 * Las tarjetas, la tabla y la suma de los pedidos dicen lo mismo porque salen de la misma respuesta.
 *
 * Si la primera carga falla no oculta nada: la página que dibujó el servidor sigue a la vista.
 */
import { LazyMotion, MotionConfig, domMax } from 'motion/react';
import { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';
import { ErrorDeVentas, MENSAJE_GENERICO, pedirVentas } from './api';
import { Cifra } from './Cifra';
import {
  dineroDeNumero,
  enteroDeNumero,
  formatearDinero,
  formatearFecha,
  formatearPiezas,
  formatearPorcentaje,
  kilosDeNumero
} from './formato';
import { usarMovimientoReducido } from './movimiento';
import { Opciones } from './Opciones';
import { ordenarCortes } from './ranking';
import { Sparkline } from './Sparkline';
import { TablaDeVentas } from './TablaDeVentas';
import { TarjetaCorte } from './TarjetaCorte';
import { TarjetaEstadistica } from './TarjetaEstadistica';
import type { Medida, Orden, Ventas } from './tipos';

/** Cuántos cortes enseña el ranking antes de ofrecer los demás. */
const CORTES_VISIBLES = 9;

const PERIODOS_POR_DEFECTO: ReadonlyArray<number> = [7, 30];

const MEDIDAS: ReadonlyArray<{ valor: Medida; etiqueta: string }> = [
  { valor: 'kilos', etiqueta: 'Kilos' },
  { valor: 'piezas', etiqueta: 'Piezas' },
  { valor: 'ingresos', etiqueta: 'Ingresos' },
  { valor: 'pedidos', etiqueta: 'Pedidos' }
];

const ORDENES: ReadonlyArray<{ valor: Orden; etiqueta: string }> = [
  { valor: 'mas', etiqueta: 'Más vendidos' },
  { valor: 'menos', etiqueta: 'Menos vendidos' }
];

/** Qué decir cuando ningún corte tiene nada en la medida elegida. */
const SIN_CORTES: Record<Medida, string> = {
  kilos: 'En este periodo ningún corte se vendió por kilo.',
  piezas: 'En este periodo ningún corte se vendió por pieza.',
  ingresos: 'En este periodo ningún corte dejó ingresos.',
  pedidos: 'En este periodo ningún corte tuvo pedidos.'
};

/** Los cortes que se quedan fuera del ranking porque no tienen esa medida: los de la otra forma de venta. */
const QUIENES_NO_ENTRAN: Partial<Record<Medida, string>> = {
  kilos: 'Los cortes que se venden por pieza',
  piezas: 'Los cortes que se venden por kilo'
};

const CARGANDO = 'Cargando las ventas…';

function contarCortes(cuenta: number): string {
  return cuenta === 0 ? 'ningún corte' : `${cuenta} ${cuenta === 1 ? 'corte' : 'cortes'}`;
}

function fraseDelPeriodo(ventas: Ventas): string {
  const dias = `Ventas de los últimos ${ventas.dias} días`;
  return ventas.cortes.length === 0 ? `${dias}: sin ventas.` : `${dias}: ${contarCortes(ventas.cortes.length)}.`;
}

function fraseDelRanking(cuenta: number, medida: Medida, orden: Orden): string {
  const sentido = orden === 'mas' ? 'de más a menos vendido' : 'de menos a más vendido';
  return `Ranking por ${medida}, ${sentido}: ${contarCortes(cuenta)}.`;
}

interface Fallo {
  /** El periodo que se estaba pidiendo, para volver a pedirlo. */
  dias: number;
  /** Si lo pidió la persona al cambiar de periodo, y no la primera carga. */
  porUsuario: boolean;
  mensaje: string;
}

export interface GraficaVentasProps {
  /** La dirección que contesta con JSON cuando la petición trae `X-Requested-With: XMLHttpRequest`. */
  endpoint: string;
  /** El periodo con el que llegó la página. */
  diasInicial: number;
  /** Los periodos que el servidor acepta: él es quien los decide, la isla solo los ofrece. */
  periodos?: ReadonlyArray<number>;
  /** Lo que el servidor avisó de un periodo mal escrito en la dirección. */
  aviso?: string;
  /** Dice si la isla ya tiene datos en pantalla, para que la página del servidor se esconda o se quede. */
  alEstado?: (listo: boolean) => void;
}

export function GraficaVentas({
  endpoint,
  diasInicial,
  periodos = PERIODOS_POR_DEFECTO,
  aviso: avisoInicial,
  alEstado
}: GraficaVentasProps): JSX.Element {
  const id = useId();
  const reducido = usarMovimientoReducido();
  const [ventas, setVentas] = useState<Ventas | null>(null);
  const [pedido, setPedido] = useState<number | null>(diasInicial);
  const [cargando, setCargando] = useState(true);
  const [fallo, setFallo] = useState<Fallo | null>(null);
  const [aviso, setAviso] = useState(avisoInicial);
  const [medida, setMedida] = useState<Medida>('ingresos');
  const [orden, setOrden] = useState<Orden>('mas');
  const [verTodos, setVerTodos] = useState(false);
  // Lo único que se anuncia a un lector de pantalla, en una sola región viva: el resultado de cada
  // cambio, no cada tarjeta que se movió.
  const [anuncio, setAnuncio] = useState(CARGANDO);
  const peticion = useRef<{ numero: number; control: AbortController | null }>({ numero: 0, control: null });

  const cargar = useCallback(
    (dias: number, porUsuario: boolean) => {
      peticion.current.control?.abort();
      const control = new AbortController();
      const numero = peticion.current.numero + 1;
      peticion.current = { numero, control };
      setPedido(dias);
      setCargando(true);
      setFallo(null);
      setAnuncio(CARGANDO);

      pedirVentas(endpoint, dias, control.signal).then(
        (datos) => {
          // Una respuesta que llega tarde, de una petición que ya no es la última, no se pinta.
          if (peticion.current.numero !== numero) return;
          setVentas(datos);
          setPedido(null);
          setCargando(false);
          setAnuncio(fraseDelPeriodo(datos));
          if (porUsuario) {
            setAviso(undefined);
            window.history.replaceState(null, '', `${window.location.pathname}?dias=${datos.dias}`);
          }
        },
        (error: unknown) => {
          if (peticion.current.numero !== numero) return;
          setPedido(null);
          setCargando(false);
          setAnuncio('');
          setFallo({ dias, porUsuario, mensaje: error instanceof ErrorDeVentas ? error.message : MENSAJE_GENERICO });
        }
      );
    },
    [endpoint]
  );

  useEffect(() => {
    cargar(diasInicial, false);
    return () => {
      peticion.current.control?.abort();
      peticion.current = { numero: peticion.current.numero + 1, control: null };
    };
  }, [cargar, diasInicial]);

  const hayDatos = ventas !== null;
  useEffect(() => {
    alEstado?.(hayDatos);
  }, [hayDatos, alEstado]);

  const ranking = useMemo(() => (ventas ? ordenarCortes(ventas.cortes, medida, orden) : null), [ventas, medida, orden]);

  const elegirMedida = (nueva: Medida): void => {
    setMedida(nueva);
    if (ventas) setAnuncio(fraseDelRanking(ordenarCortes(ventas.cortes, nueva, orden).total, nueva, orden));
  };

  const elegirOrden = (nuevo: Orden): void => {
    setOrden(nuevo);
    if (ventas) setAnuncio(fraseDelRanking(ordenarCortes(ventas.cortes, medida, nuevo).total, medida, nuevo));
  };

  const periodoMarcado = pedido ?? ventas?.dias ?? diasInicial;
  const mensajeDelFallo = fallo
    ? ventas && fallo.porUsuario
      ? `No se pudieron cargar los últimos ${fallo.dias} días. Se sigue mostrando el periodo anterior.`
      : fallo.mensaje
    : null;

  return (
    <LazyMotion features={domMax}>
      <MotionConfig reducedMotion={reducido ? 'always' : 'never'}>
        <div
          className="flex min-w-0 flex-col gap-4 lg:gap-6"
          data-movimiento={reducido ? 'reducido' : 'completo'}
          aria-busy={cargando}
        >
          <p role="status" className="sr-only">
            {anuncio}
          </p>

          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex min-w-0 flex-col gap-1">
              <h2 className="font-display text-titulo">¿Qué cortes se venden más?</h2>
              {ventas ? (
                <p className="text-meta tabular-nums text-text-muted">
                  Del <time dateTime={ventas.desde}>{formatearFecha(ventas.desde)}</time> al{' '}
                  <time dateTime={ventas.hasta}>{formatearFecha(ventas.hasta)}</time>
                </p>
              ) : null}
            </div>
            <Opciones
              leyenda="Periodo"
              nombre={`${id}-periodo`}
              valor={periodoMarcado}
              opciones={periodos.map((dias) => ({ valor: dias, etiqueta: `Últimos ${dias} días` }))}
              alElegir={(dias) => cargar(dias, true)}
            />
          </div>

          {aviso && ventas ? (
            <p className="rounded-control border border-border bg-surface-2 p-3 text-meta text-text-muted">
              {`${aviso} Se muestran los últimos ${ventas.dias} días.`}
            </p>
          ) : null}

          {fallo && mensajeDelFallo ? (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-3 rounded-control border border-danger bg-surface-2 p-3 text-ui text-text"
            >
              <p>{mensajeDelFallo}</p>
              <button
                type="button"
                onClick={() => cargar(fallo.dias, fallo.porUsuario)}
                className="inline-flex min-h-11 items-center justify-center whitespace-nowrap rounded-control border border-border-control bg-surface-3 px-3 text-ui font-semibold text-text transition-[background-color,scale] duration-160 ease-out-strong hover:bg-surface-2 active:scale-[0.97] motion-reduce:transition-none"
              >
                Reintentar
              </button>
            </div>
          ) : null}

          {ventas === null ? (
            fallo ? null : (
              <Esqueleto />
            )
          ) : ventas.cortes.length === 0 ? (
            <p className="rounded-control border border-border bg-surface-2 p-4 text-ui text-text-muted">
              Aún no hay ventas en este periodo.
            </p>
          ) : (
            <>
              <section className="flex min-w-0 flex-col gap-3">
                <h3 className="sr-only">Resumen del periodo</h3>
                <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                  <TarjetaEstadistica
                    indice={0}
                    etiqueta="Kilos vendidos"
                    valor={<Cifra valor={Number(ventas.totales.kilos)} formato={kilosDeNumero} reducido={reducido} />}
                    detalle={ventas.totales.piezas > 0 ? `y ${formatearPiezas(ventas.totales.piezas)}` : undefined}
                    grafica={
                      <Sparkline
                        etiqueta="Kilos vendidos"
                        valores={ventas.serie.map((dia) => Number(dia.kilos))}
                        desde={ventas.desde}
                        hasta={ventas.hasta}
                        retraso={0.1}
                      />
                    }
                  />
                  <TarjetaEstadistica
                    indice={1}
                    etiqueta="Ingresos"
                    valor={<Cifra valor={Number(ventas.totales.ingresos_mxn)} formato={dineroDeNumero} reducido={reducido} />}
                    grafica={
                      <Sparkline
                        etiqueta="Ingresos"
                        valores={ventas.serie.map((dia) => Number(dia.ingresos_mxn))}
                        desde={ventas.desde}
                        hasta={ventas.hasta}
                        retraso={0.15}
                      />
                    }
                  />
                  <TarjetaEstadistica
                    indice={2}
                    etiqueta="Pedidos"
                    valor={<Cifra valor={ventas.totales.pedidos} formato={enteroDeNumero} reducido={reducido} />}
                    detalle="Cada pedido cuenta una vez"
                    grafica={
                      <Sparkline
                        etiqueta="Pedidos"
                        valores={ventas.serie.map((dia) => dia.pedidos)}
                        desde={ventas.desde}
                        hasta={ventas.hasta}
                        retraso={0.2}
                      />
                    }
                  />
                  <TarjetaEstadistica
                    indice={3}
                    etiqueta="Corte líder"
                    valor={ventas.cortes[0].nombre}
                    detalle={
                      ventas.cortes[0].participacion.ingresos !== null
                        ? `${formatearDinero(ventas.cortes[0].ingresos_mxn)} · ${formatearPorcentaje(ventas.cortes[0].participacion.ingresos)} de los ingresos`
                        : formatearDinero(ventas.cortes[0].ingresos_mxn)
                    }
                  />
                </dl>
              </section>

              <section aria-labelledby={`${id}-ranking`} className="flex min-w-0 flex-col gap-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h3 id={`${id}-ranking`} className="text-lead font-semibold">
                    Ranking de cortes
                  </h3>
                  <div className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-2">
                    <Opciones
                      leyenda="Medida del ranking"
                      nombre={`${id}-medida`}
                      valor={medida}
                      opciones={MEDIDAS}
                      alElegir={elegirMedida}
                    />
                    <Opciones
                      leyenda="Orden del ranking"
                      nombre={`${id}-orden`}
                      valor={orden}
                      opciones={ORDENES}
                      alElegir={elegirOrden}
                    />
                  </div>
                </div>

                {ranking && ranking.total > 0 ? (
                  <>
                    <ol
                      role="list"
                      id={`${id}-lista`}
                      aria-labelledby={`${id}-ranking`}
                      className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3"
                    >
                      {ranking.filas.slice(0, verTodos ? undefined : CORTES_VISIBLES).map((fila, indice) => (
                        <TarjetaCorte
                          key={fila.corte.id}
                          fila={fila}
                          posicion={indice + 1}
                          medida={medida}
                          esLider={fila.fraccion === 1}
                        />
                      ))}
                    </ol>
                    {ranking.total > CORTES_VISIBLES ? (
                      <button
                        type="button"
                        aria-expanded={verTodos}
                        aria-controls={`${id}-lista`}
                        onClick={() => setVerTodos((abierto) => !abierto)}
                        className="inline-flex min-h-11 w-fit items-center justify-center whitespace-nowrap rounded-control border border-border-control bg-surface-2 px-3 text-ui text-text transition-[background-color,scale] duration-160 ease-out-strong hover:bg-surface-3 active:scale-[0.97] motion-reduce:transition-none"
                      >
                        {verTodos ? `Ver solo los ${CORTES_VISIBLES} primeros` : `Ver los ${ranking.total} cortes`}
                      </button>
                    ) : null}
                  </>
                ) : (
                  <p className="rounded-control border border-border bg-surface-2 p-4 text-ui text-text-muted">
                    {SIN_CORTES[medida]}
                  </p>
                )}

                {ranking && ranking.total > 0 && ranking.total < ventas.cortes.length && QUIENES_NO_ENTRAN[medida] ? (
                  <p className="text-meta text-text-muted">
                    {`${QUIENES_NO_ENTRAN[medida]} (${ventas.cortes.length - ranking.total}) no tienen ${medida} y no entran en este ranking.`}
                  </p>
                ) : null}
              </section>

              <section
                aria-labelledby={`${id}-tabla`}
                className="flex min-w-0 flex-col gap-3 rounded-card border border-border bg-surface-1 p-4 lg:p-6"
              >
                <h3 id={`${id}-tabla`} className="text-lead font-semibold">
                  Tabla de ventas
                </h3>
                <TablaDeVentas ventas={ventas} />
              </section>
            </>
          )}
        </div>
      </MotionConfig>
    </LazyMotion>
  );
}

/** Lo que se ve mientras llega la primera respuesta: la forma de lo que va a aparecer, sin cifras. */
function Esqueleto(): JSX.Element {
  return (
    <div aria-hidden="true" className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[0, 1, 2, 3].map((tarjeta) => (
          <div
            key={tarjeta}
            className="h-28 animate-pulse rounded-card border border-border bg-surface-1 motion-reduce:animate-none"
          />
        ))}
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {[0, 1, 2].map((tarjeta) => (
          <div
            key={tarjeta}
            className="h-24 animate-pulse rounded-card border border-border bg-surface-2 motion-reduce:animate-none"
          />
        ))}
      </div>
    </div>
  );
}
