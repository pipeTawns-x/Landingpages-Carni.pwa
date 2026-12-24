/**
 * El tablero de la tienda, en sus dos versiones. En el Inicio, donde se ve todo de una vez: cuánto se
 * vendió, cuándo, por dónde llegó, qué cortes, a qué hora y quién compró. En la página de ventas,
 * los cortes a detalle: el que más se vende, la lista completa y la tabla con todos los números.
 *
 * Se lee como la gráfica de una casa de bolsa: en seis temporalidades (cada barra es una hora, un día,
 * una semana, un mes, seis meses o un año) y con flechas para caminar hacia atrás en el tiempo. Una sola
 * temporalidad y una sola medida (ingresos, kilos, pedidos o piezas) mandan en todo el tablero; la medida
 * se elige tocando una de las cuatro tarjetas.
 *
 * La isla le pide los datos al servidor con un GET de Ajax a la misma dirección de la página (en la
 * pestaña de red de las herramientas del navegador se ven la petición y su respuesta en JSON) y los
 * dibuja. No suma dinero ni kilos: cada total, cada participación y cada barra ya vienen sumados por
 * el servidor con Decimal. Aquí solo se ordena, se mide una barra contra otra, se juntan los
 * porcentajes de los cortes que comparten loseta y se escriben los números.
 * Las tarjetas, la tabla y la suma de los pedidos dicen lo mismo porque salen de la misma respuesta.
 *
 * Si la primera carga falla no oculta nada: la página que dibujó el servidor sigue a la vista.
 */
import { LazyMotion, MotionConfig, domMax } from 'motion/react';
import { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';
import { ErrorDeVentas, MENSAJE_GENERICO, pedirVentas, type Peticion } from './api';
import { BarrasDeVentas } from './BarrasDeVentas';
import { tamanoDeCifras } from './CifraGrande';
import { repartirTintas } from './colores';
import { CortesPorPedido } from './CortesPorPedido';
import { EnlaceATodos } from './EnlaceATodos';
import { Flecha } from './Flecha';
import { ListaDeCortes } from './ListaDeCortes';
import { MapaDeHoras } from './MapaDeHoras';
import { MediaLuna } from './MediaLuna';
import { formatoDe, MEDIDAS, valorEn } from './medidas';
import { Mosaico } from './Mosaico';
import { usarMovimientoReducido } from './movimiento';
import { Opciones } from './Opciones';
import { QuienCompra } from './QuienCompra';
import { ordenarCortes } from './ranking';
import { TablaDeVentas } from './TablaDeVentas';
import { TarjetaLider } from './TarjetaLider';
import { TarjetaMedida } from './TarjetaMedida';
import { TEMPORALIDADES, TODAS, compararCon, nombrarDuracion, nombrarRango } from './temporalidad';
import { Tiempo } from './Tiempo';
import type { Medida, Orden, Temporalidad, Ventas } from './tipos';

/** Cuántos cortes enseña la lista antes de ofrecer los demás; en el Inicio, los demás van en su página. */
const CORTES_VISIBLES = 8;
const CORTES_EN_EL_INICIO = 5;

const BOTON =
  'inline-flex min-h-11 w-fit items-center justify-center gap-2 whitespace-nowrap rounded-pill border border-border-control px-4 text-ui font-semibold text-text transition-[background-color,scale] duration-160 ease-out-strong hover:bg-surface-3 active:scale-[0.97] motion-reduce:transition-none';

const ORDENES: ReadonlyArray<{ valor: Orden; etiqueta: string }> = [
  { valor: 'mas', etiqueta: 'Más vendidos' },
  { valor: 'menos', etiqueta: 'Menos vendidos' }
];

/** En el Inicio el título ya dice de qué es el orden, y las fichas caben a su lado. */
const ORDENES_DEL_INICIO: ReadonlyArray<{ valor: Orden; etiqueta: string }> = [
  { valor: 'mas', etiqueta: 'Más' },
  { valor: 'menos', etiqueta: 'Menos' }
];

/** Qué decir cuando ningún corte tiene nada en la medida elegida. */
const SIN_CORTES: Record<Medida, string> = {
  kilos: 'En este periodo ningún corte se vendió por kilo.',
  piezas: 'En este periodo ningún corte se vendió por pieza.',
  ingresos: 'En este periodo ningún corte dejó ingresos.',
  pedidos: 'En este periodo ningún corte tuvo pedidos.'
};

/** Los cortes que se quedan fuera de la lista porque no tienen esa medida: los de la otra forma de venta. */
const QUIENES_NO_ENTRAN: Partial<Record<Medida, string>> = {
  kilos: 'Los cortes que se venden por pieza',
  piezas: 'Los cortes que se venden por kilo'
};

const CARGANDO = 'Cargando las ventas…';

function contarCortes(cuenta: number): string {
  return cuenta === 0 ? 'ningún corte' : `${cuenta} ${cuenta === 1 ? 'corte' : 'cortes'}`;
}

function fraseDelTablero(ventas: Ventas): string {
  const cuales = `Ventas ${TEMPORALIDADES[ventas.por].cada}, ${nombrarRango(ventas)}`;
  return `${cuales}: ${ventas.cortes.length === 0 ? 'sin ventas' : contarCortes(ventas.cortes.length)}.`;
}

function fraseSinVentas({ por, en_curso: enCurso }: Ventas): string {
  if (por !== 'hora') return 'Aún no hay ventas en este periodo.';
  return enCurso === null ? 'Ese día no hubo ventas.' : 'Hoy todavía no hay ventas.';
}

/** El tablero que se pide, como se escribe en una dirección. */
function comoDireccion({ por, hasta }: Peticion): string {
  return `?por=${por}${hasta ? `&hasta=${hasta}` : ''}`;
}

/** El día en que termina lo que se está mirando, o null si llega a hoy: mañana, ese hoy será otro. */
function terminaEn(ventas: Ventas): string | null {
  return ventas.despues === null ? null : ventas.hasta;
}

function fraseDelRanking(cuenta: number, medida: Medida, orden: Orden): string {
  const sentido = orden === 'mas' ? 'de más a menos vendido' : 'de menos a más vendido';
  return `Cortes por ${medida}, ${sentido}: ${contarCortes(cuenta)}.`;
}

interface Fallo {
  /** Lo que se estaba pidiendo, para volver a pedirlo. */
  peticion: Peticion;
  /** Si lo pidió la persona al elegir otro tablero, y no la primera carga. */
  porUsuario: boolean;
  mensaje: string;
}

/** `completo` es la página de ventas, corte por corte; `resumen` es el Inicio, con todo lo que pasa. */
export type Modo = 'completo' | 'resumen';

const CUADRICULA = 'grid min-w-0 gap-3 @2xl/tablero:grid-cols-2 @4xl/tablero:grid-cols-12 @4xl/tablero:gap-4';

/** Cuánto ocupa cada pieza en la cuadrícula: dos columnas en una tableta, doce en una computadora. */
const LUGARES = {
  completo: '@2xl/tablero:col-span-2 @4xl/tablero:col-span-12',
  barras: '@2xl/tablero:col-span-2 @4xl/tablero:col-span-8',
  ancho: '@2xl/tablero:col-span-2 @4xl/tablero:col-span-7',
  mediano: '@4xl/tablero:col-span-5',
  angosto: '@4xl/tablero:col-span-4',
  quien: '@2xl/tablero:col-span-2 @4xl/tablero:col-span-5'
} as const;

/** Cómo va la isla: espera la primera respuesta, ya tiene datos en pantalla o no los consiguió. */
export type Estado = 'esperando' | 'listo' | 'fallo';

export interface GraficaVentasProps {
  /** La dirección que contesta con JSON cuando la petición trae `X-Requested-With: XMLHttpRequest`. */
  endpoint: string;
  /** La temporalidad con la que llegó la página. */
  por: Temporalidad;
  /** El día en que termina el tablero de la página, si es de otro tiempo. */
  hasta?: string | null;
  /** Las temporalidades que el servidor acepta: él es quien las decide, la isla solo las ofrece. */
  temporalidades?: ReadonlyArray<Temporalidad>;
  /** Lo que el servidor avisó de una dirección mal escrita. */
  aviso?: string;
  modo?: Modo;
  /** Dice cómo va la isla, para que la página quite la espera y esconda o deje su propia versión. */
  alEstado?: (estado: Estado) => void;
}

export function GraficaVentas({
  endpoint,
  por: porInicial,
  hasta: hastaInicial = null,
  temporalidades = TODAS,
  aviso: avisoInicial,
  modo = 'completo',
  alEstado
}: GraficaVentasProps): JSX.Element {
  const id = useId();
  const reducido = usarMovimientoReducido();
  const [ventas, setVentas] = useState<Ventas | null>(null);
  // La temporalidad que ya se pidió y todavía no llega: su ficha se marca desde que se toca.
  const [pedida, setPedida] = useState<Temporalidad | null>(porInicial);
  const [cargando, setCargando] = useState(true);
  const [fallo, setFallo] = useState<Fallo | null>(null);
  const [tropezo, setTropezo] = useState(false);
  const [aviso, setAviso] = useState(avisoInicial);
  const [medida, setMedida] = useState<Medida>('ingresos');
  const [orden, setOrden] = useState<Orden>('mas');
  const [verTodos, setVerTodos] = useState(false);
  // El corte que se está señalando, en el mosaico o en la lista: se resalta en los dos.
  const [senalado, setSenalado] = useState<number | null>(null);
  // Lo único que se anuncia a un lector de pantalla, en una sola región viva: el resultado de cada
  // cambio, no cada tarjeta que se movió.
  const [anuncio, setAnuncio] = useState(CARGANDO);
  const peticion = useRef<{ numero: number; control: AbortController | null }>({ numero: 0, control: null });

  const cargar = useCallback(
    (tablero: Peticion, porUsuario: boolean) => {
      peticion.current.control?.abort();
      const control = new AbortController();
      const numero = peticion.current.numero + 1;
      peticion.current = { numero, control };
      setPedida(tablero.por);
      setCargando(true);
      setFallo(null);
      setAnuncio(CARGANDO);

      pedirVentas(endpoint, tablero, control.signal).then(
        (datos) => {
          // Una respuesta que llega tarde, de una petición que ya no es la última, no se pinta.
          if (peticion.current.numero !== numero) return;
          setVentas(datos);
          setPedida(null);
          setCargando(false);
          setAnuncio(fraseDelTablero(datos));
          if (porUsuario) setAviso(undefined);
          // Solo la página de ventas guarda lo que se mira en su dirección; el Inicio no lo lleva.
          if (porUsuario && modo === 'completo') {
            const direccion = comoDireccion({ por: datos.por, hasta: terminaEn(datos) });
            window.history.replaceState(null, '', `${window.location.pathname}${direccion}`);
          }
        },
        (error: unknown) => {
          if (peticion.current.numero !== numero) return;
          setPedida(null);
          setCargando(false);
          setAnuncio('');
          setTropezo(true);
          setFallo({ peticion: tablero, porUsuario, mensaje: error instanceof ErrorDeVentas ? error.message : MENSAJE_GENERICO });
        }
      );
    },
    [endpoint, modo]
  );

  useEffect(() => {
    cargar({ por: porInicial, hasta: hastaInicial }, false);
    return () => {
      peticion.current.control?.abort();
      peticion.current = { numero: peticion.current.numero + 1, control: null };
    };
  }, [cargar, porInicial, hastaInicial]);

  const estado: Estado = ventas ? 'listo' : fallo ? 'fallo' : 'esperando';
  const reintentando = estado === 'esperando' && tropezo;
  useEffect(() => {
    alEstado?.(estado);
  }, [estado, alEstado]);

  const lista = useMemo(() => (ventas ? ordenarCortes(ventas.cortes, medida, orden) : null), [ventas, medida, orden]);
  const deMasAMenos = useMemo(() => (ventas ? ordenarCortes(ventas.cortes, medida, 'mas').filas : []), [ventas, medida]);
  const tintas = useMemo(() => repartirTintas(ventas?.cortes ?? []), [ventas]);

  const elegirMedida = (nueva: Medida): void => {
    setMedida(nueva);
    if (ventas) setAnuncio(fraseDelRanking(ordenarCortes(ventas.cortes, nueva, orden).total, nueva, orden));
  };

  const elegirOrden = (nuevo: Orden): void => {
    setOrden(nuevo);
    if (ventas) setAnuncio(fraseDelRanking(ordenarCortes(ventas.cortes, medida, nuevo).total, medida, nuevo));
  };

  const marcada = pedida ?? ventas?.por ?? porInicial;
  const elegirTemporalidad = (por: Temporalidad): void => cargar({ por, hasta: ventas ? terminaEn(ventas) : hastaInicial }, true);
  const mensajeDelFallo = fallo
    ? ventas && fallo.porUsuario
      ? `No se pudieron cargar las ventas ${TEMPORALIDADES[fallo.peticion.por].cada}. Se sigue mostrando lo de antes.`
      : fallo.mensaje
    : null;

  const fuera = QUIENES_NO_ENTRAN[medida];
  const tamano = tamanoDeCifras(
    ventas ? MEDIDAS.map(({ valor }) => formatoDe(valor)(valorEn(ventas.totales, valor))) : ['']
  );
  const enElInicio = modo === 'resumen';
  // En el Inicio la lista completa vive en otra página: la de ventas, con lo mismo que se está mirando.
  const paginaDeVentas =
    enElInicio && ventas ? `${endpoint}${comoDireccion({ por: ventas.por, hasta: terminaEn(ventas) })}` : undefined;
  // Un solo día ya se ve por hora en las barras: el mapa de las horas de la semana diría lo mismo.
  const unSoloDia = ventas?.por === 'hora';
  // En un teléfono la lista del Inicio, que va justo antes, ya dice cuánto pesa cada corte.
  const lugarDelMosaico = enElInicio ? `${LUGARES.ancho} @max-2xl/tablero:hidden` : LUGARES.ancho;

  return (
    <LazyMotion features={domMax}>
      <MotionConfig reducedMotion={reducido ? 'always' : 'never'}>
        <div
          className="@container/tablero flex min-w-0 flex-col gap-3 lg:gap-4"
          data-movimiento={reducido ? 'reducido' : 'completo'}
          aria-busy={cargando}
        >
          {/* La primera vez la espera la dibuja la página; al reintentar tras un fallo se lee aquí. */}
          <p role="status" className={`${reintentando ? 'text-ui text-text-muted' : 'sr-only'}`}>
            {anuncio}
          </p>

          {estado === 'esperando' ? null : (
            <div className="vidrio flex flex-col gap-1 p-2 @2xl/tablero:gap-2 @5xl/tablero:flex-row @5xl/tablero:items-center @5xl/tablero:justify-between">
              <div className="grid min-w-0 grid-cols-[1fr_auto] items-center @2xl/tablero:flex @2xl/tablero:gap-x-3">
                <h2 className="flex min-h-11 items-center pl-2 font-display text-titulo leading-tight @2xl/tablero:mr-auto @4xl/tablero:pl-4 @5xl/tablero:mr-3">
                  {enElInicio ? 'Cómo va la tienda' : '¿Qué cortes se venden más?'}
                </h2>
                {ventas ? <Tiempo ventas={ventas} alIr={(hasta) => cargar({ por: ventas.por, hasta }, true)} /> : null}
              </div>
              <Opciones
                leyenda="Cada barra es"
                nombre={`${id}-temporalidad`}
                valor={marcada}
                opciones={temporalidades.map((por) => ({ valor: por, etiqueta: TEMPORALIDADES[por].ficha }))}
                alElegir={elegirTemporalidad}
                repartidas
              />
            </div>
          )}

          {aviso && ventas ? (
            <p className="vidrio p-3 text-meta text-text-muted">
              {`${aviso} Se muestran los últimos 7 días.`}
            </p>
          ) : null}

          {fallo && mensajeDelFallo ? (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-3 vidrio vidrio--alerta p-3 text-ui text-text"
            >
              <p>{mensajeDelFallo}</p>
              <button type="button" onClick={() => cargar(fallo.peticion, fallo.porUsuario)} className={BOTON}>
                Reintentar
              </button>
            </div>
          ) : null}

          {ventas === null ? null : ventas.cortes.length === 0 ? (
            <p className="vidrio p-6 text-ui text-text-muted">{fraseSinVentas(ventas)}</p>
          ) : (
            <>
              <fieldset className="min-w-0">
                <legend className="sr-only">Medida del tablero</legend>
                <div className="grid grid-cols-2 gap-3 @4xl/tablero:grid-cols-4 @4xl/tablero:gap-4">
                  {MEDIDAS.map(({ valor, etiqueta }, indice) => (
                    <TarjetaMedida
                      key={valor}
                      grupo={`${id}-medida`}
                      etiqueta={etiqueta}
                      valor={valorEn(ventas.totales, valor)}
                      formato={formatoDe(valor)}
                      cambio={ventas.cambio[valor]}
                      comparacion={compararCon(ventas)}
                      serie={ventas.serie.map((barra) => valorEn(barra, valor))}
                      resaltada={ventas.en_curso ?? ventas.serie.length - 1}
                      tamano={tamano}
                      elegida={valor === medida}
                      alElegir={() => elegirMedida(valor)}
                      indice={indice}
                      reducido={reducido}
                    />
                  ))}
                </div>
              </fieldset>

              <div className={CUADRICULA}>
                {deMasAMenos.length > 0 ? (
                  <>
                    <BarrasDeVentas
                      key={`${ventas.por}-${ventas.hasta}`}
                      ventas={ventas}
                      medida={medida}
                      id={`${id}-barras`}
                      lugar={LUGARES.barras}
                    />
                    {enElInicio ? null : (
                      <TarjetaLider
                        mayor={deMasAMenos[0]}
                        menor={deMasAMenos.length > 1 ? deMasAMenos[deMasAMenos.length - 1] : null}
                        medida={medida}
                        id={`${id}-lider`}
                      />
                    )}
                    <MediaLuna
                      ventas={ventas}
                      medida={medida}
                      id={`${id}-canales`}
                      lugar={enElInicio ? LUGARES.angosto : LUGARES.mediano}
                    />
                    {enElInicio && lista ? (
                      <section
                        aria-labelledby={`${id}-cortes`}
                        className={`flex min-w-0 flex-col gap-4 vidrio p-4 @4xl/tablero:p-6 ${LUGARES.mediano}`}
                      >
                        <div className="flex min-h-13 flex-wrap items-center justify-between gap-3">
                          <h3 id={`${id}-cortes`} className="text-titulo">
                            {orden === 'mas' ? 'Lo que más se vende' : 'Lo que menos se vende'}
                          </h3>
                          <Opciones
                            leyenda="Orden de los cortes"
                            nombre={`${id}-orden`}
                            valor={orden}
                            opciones={ORDENES_DEL_INICIO}
                            alElegir={elegirOrden}
                          />
                        </div>
                        <ListaDeCortes
                          filas={lista.filas.slice(0, CORTES_EN_EL_INICIO)}
                          medida={medida}
                          tintas={tintas}
                          senalado={senalado}
                          alSenalar={setSenalado}
                          id={`${id}-lista`}
                          titulo={`${id}-cortes`}
                          unaColumna
                        />
                        {paginaDeVentas ? <EnlaceATodos href={paginaDeVentas} /> : null}
                      </section>
                    ) : null}
                    {medida === 'pedidos' ? (
                      <CortesPorPedido
                        filas={deMasAMenos}
                        pedidos={ventas.totales.pedidos}
                        tintas={tintas}
                        id={`${id}-mosaico`}
                        lugar={lugarDelMosaico}
                      />
                    ) : (
                      <Mosaico
                        filas={deMasAMenos}
                        medida={medida}
                        tintas={tintas}
                        senalado={senalado}
                        alSenalar={setSenalado}
                        id={`${id}-mosaico`}
                        duracion={nombrarDuracion(ventas)}
                        verTodos={paginaDeVentas}
                        lugar={lugarDelMosaico}
                      />
                    )}
                  </>
                ) : (
                  <p className={`vidrio p-6 text-ui text-text-muted ${LUGARES.completo}`}>{SIN_CORTES[medida]}</p>
                )}
                {enElInicio ? (
                  <>
                    {unSoloDia ? null : <MapaDeHoras ventas={ventas} id={`${id}-horas`} lugar={LUGARES.ancho} />}
                    <QuienCompra
                      ventas={ventas}
                      id={`${id}-quien`}
                      lugar={unSoloDia ? LUGARES.completo : LUGARES.quien}
                      extendida={unSoloDia}
                    />
                  </>
                ) : null}
              </div>

              {modo === 'completo' && lista && lista.total > 0 ? (
                <section
                  aria-labelledby={`${id}-cortes`}
                  className="flex min-w-0 flex-col gap-4 vidrio p-4 @4xl/tablero:p-6"
                >
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <h3 id={`${id}-cortes`} className="text-titulo">
                      Todos los cortes
                    </h3>
                    <Opciones
                      leyenda="Orden de los cortes"
                      nombre={`${id}-orden`}
                      valor={orden}
                      opciones={ORDENES}
                      alElegir={elegirOrden}
                    />
                  </div>
                  <ListaDeCortes
                    filas={lista.filas.slice(0, verTodos ? undefined : CORTES_VISIBLES)}
                    medida={medida}
                    tintas={tintas}
                    senalado={senalado}
                    alSenalar={setSenalado}
                    id={`${id}-lista`}
                    titulo={`${id}-cortes`}
                  />
                  {lista.total > CORTES_VISIBLES ? (
                    <button
                      type="button"
                      aria-expanded={verTodos}
                      aria-controls={`${id}-lista`}
                      onClick={() => setVerTodos((abierto) => !abierto)}
                      className={BOTON}
                    >
                      {verTodos ? `Ver solo los ${CORTES_VISIBLES} primeros` : `Ver los ${lista.total} cortes`}
                    </button>
                  ) : null}
                  {lista.total < ventas.cortes.length && fuera ? (
                    <p className="text-meta text-text-muted">
                      {`${fuera} (${ventas.cortes.length - lista.total}) no tienen ${medida} y no entran en esta lista.`}
                    </p>
                  ) : null}
                </section>
              ) : null}

              {modo === 'completo' ? (
                <details className="group vidrio p-4 @4xl/tablero:px-6">
                  <summary className="flex min-h-11 cursor-pointer items-center justify-between gap-3 text-ui font-semibold marker:content-none">
                    Ver la tabla con todos los números
                    <Flecha className="size-5 rotate-90 transition-transform duration-160 group-open:rotate-0 motion-reduce:transition-none" />
                  </summary>
                  <div className="pt-3">
                    <TablaDeVentas ventas={ventas} />
                  </div>
                </details>
              ) : null}
            </>
          )}
        </div>
      </MotionConfig>
    </LazyMotion>
  );
}
