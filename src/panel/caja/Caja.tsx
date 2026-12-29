import { useEffect, useMemo, useRef, useState } from 'react';
import { Receipt, Search, Trash2 } from 'lucide-react';
import { normalizarCantidad } from '@src/lib/solicitudLinea';
import { formatearDinero, formatearDolares } from '@src/ventas/formato';
import { cn } from '../comun/cn';
import { Combobox } from './Combobox';
import { Configurador, ETIQUETA_MODO, estimarDeLista, estimarLinea } from './Configurador';
import { Impresora, type PedidoImpreso, type VentaImpresa } from './Impresora';
import { Precio } from './Precio';
import { lineasParaServidor } from './api';
import { cuerpoDeCuenta, cuerpoDePuntos, mensajeDePuntos, puedePedirPuntos, puntosEnEspera } from './puntos';
import { Registro } from './Registro';
import { Revision } from './Revision';
import { useBusqueda } from './useBusqueda';
import { useMoneda } from './useMoneda';
import type { ApiCaja, BusquedaCuenta, ClienteCaja, ConfigCaja, CotizacionServidor, LineaTicket, ProductoCaja, RespuestaCotizacion } from './tipos';

interface Props {
  api: ApiCaja;
  config: ConfigCaja;
  /** «Ver pedido», on the printer: the detail of the order. */
  alCobrar?: (url: string) => void;
}

/** The code of an order, never repeated: the first eight characters of its id. */
const codigoDe = (url: string) => /([0-9a-f]{8})-[0-9a-f-]{27}/i.exec(url)?.[1] ?? '';

const enCentavos = (importe: string | null) => (importe === null ? 0 : Math.round(Number(importe) * 100));
const enPesos = (centavos: number) => (centavos / 100).toFixed(2);
const sumar = (importes: Array<string | null>) => importes.reduce((suma, importe) => suma + enCentavos(importe), 0);

/** Subtotal, discount and total. They always add up: the subtotal is the total plus the discount. */
function cuentas(lineas: LineaTicket[], servidor: CotizacionServidor | null) {
  const total = servidor ? enCentavos(servidor.total_mxn) : sumar(lineas.map(estimarLinea));
  const rebaja = servidor ? enCentavos(servidor.discount_mxn) : sumar(lineas.map(estimarDeLista)) - total;
  return { subtotal: enPesos(total + rebaja), rebaja: rebaja > 0 ? enPesos(rebaja) : null, total: enPesos(total) };
}

function iniciales(nombre: string): string {
  const partes = nombre.trim().split(/\s+/).filter(Boolean);
  return ((partes[0]?.[0] ?? '?') + (partes[1]?.[0] ?? '')).toUpperCase();
}

/** What the cashier asked for, in words: «500 g», «$100.00 en pesos», «3 piezas». */
function describirCantidad(l: LineaTicket): string {
  if (l.mode === 'weight') return `${l.amount} ${l.unit ?? 'kg'}`;
  if (l.mode === 'money') return `${formatearDinero(normalizarCantidad(l.amount))} en pesos`;
  return `${l.amount} ${l.amount === '1' ? 'pieza' : 'piezas'}`;
}

function MensajeError({ texto }: { texto?: string }): JSX.Element | null {
  return texto ? (
    <p role="alert" className="mt-1 text-meta text-red-text">
      {texto}
    </p>
  ) : null;
}

function Titulo({ id, children }: { id?: string; children: string }): JSX.Element {
  return (
    <h2 id={id} className="font-display text-titulo">
      {children}
    </h2>
  );
}

/** A random UUID for a ticket. `randomUUID` exists only on secure pages; the random bytes, on all. */
function nuevaClave(): string {
  return (
    crypto.randomUUID?.() ??
    '10000000-1000-4000-8000-100000000000'.replace(/[018]/g, (c) => (Number(c) ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (Number(c) / 4)))).toString(16))
  );
}

/** The counter. Each sale is a new ticket: «Nueva venta» starts it with every field empty. */
export function Caja(props: Props): JSX.Element {
  const [turno, setTurno] = useState(0);
  return <TicketEnCaja key={turno} {...props} cliente={turno === 0 ? props.config.customer : null} enfocar={turno > 0} onTerminar={() => setTurno((n) => n + 1)} />;
}

interface PropsTicket extends Props {
  /** The customer this ticket starts with. */
  cliente: ClienteCaja | null;
  /** After a sale the cursor goes back to the search, ready for the next customer. */
  enfocar: boolean;
  onTerminar: () => void;
}

function TicketEnCaja({ api, config, cliente, alCobrar = (url) => window.location.assign(url), enfocar, onTerminar }: PropsTicket): JSX.Element {
  const moneda = useMoneda(config.currency);
  // One per ticket, the same on every try: charging it twice is one sale.
  const [claveDeVenta] = useState(nuevaClave);
  const [textoProducto, setTextoProducto] = useState('');
  const [elegido, setElegido] = useState<ProductoCaja | null>(null);
  const [lineas, setLineas] = useState<LineaTicket[]>([]);
  // The last quote and the lines it is for: while they are being changed it is one step behind.
  const [cotizada, setCotizada] = useState<{ de: LineaTicket[]; respuesta: RespuestaCotizacion | null } | null>(null);
  const [nombre, setNombre] = useState(cliente?.name ?? '');
  const [telefono, setTelefono] = useState(cliente?.phone ?? '');
  const [entrega, setEntrega] = useState(config.deliveries[0]?.[0] ?? 'pickup');
  const [direccion, setDireccion] = useState('');
  const [canal, setCanal] = useState(config.channels[0]?.[0] ?? 'mostrador');
  const [pago, setPago] = useState('efectivo');
  const [notas, setNotas] = useState('');
  const [puntos, setPuntos] = useState(false);
  // The web account found for the phone (masked), and whether the cashier confirmed it with the customer.
  const [cuentaWeb, setCuentaWeb] = useState<BusquedaCuenta | null>(null);
  const [busquedaFallida, setBusquedaFallida] = useState(false);
  const [cuentaConfirmada, setCuentaConfirmada] = useState(false);
  const [buscandoCuenta, setBuscandoCuenta] = useState(false);
  const [errores, setErrores] = useState<Record<string, string>>({});
  // The sale on the printer: from «Cobrar» until the next one, or until the server refuses it.
  const [venta, setVenta] = useState<VentaImpresa | null>(null);
  // What the cashier has to look at before charging, while the question is open.
  const [revisar, setRevisar] = useState<string[] | null>(null);
  const [pedido, setPedido] = useState<PedidoImpreso | null>(null);
  const [aviso, setAviso] = useState('');
  const buscador = useRef<HTMLElement>(null);
  const contador = useRef(0);

  const productos = useBusqueda(textoProducto, 2, api.buscarProductos);
  const clientes = useBusqueda(telefono, 3, api.buscarClientes);
  const esEnvio = entrega === 'delivery';
  // Only the counter is paid on the spot: a WhatsApp order is saved and paid later, in Pedidos.
  const porCobrar = canal !== 'mostrador';
  const hayTelefono = puedePedirPuntos(telefono);

  // Editing the phone invalidates what was found for the old one.
  const cambiarTelefono = (texto: string) => {
    setTelefono(texto);
    setCuentaWeb(null);
    setBusquedaFallida(false);
    setCuentaConfirmada(false);
  };

  const buscarCuenta = async () => {
    setBuscandoCuenta(true);
    setCuentaConfirmada(false);
    const respuesta = await api.buscarCuenta(telefono).catch(() => null);
    setCuentaWeb(respuesta);
    setBusquedaFallida(respuesta === null);
    setBuscandoCuenta(false);
  };

  // The server's quote is the number that counts; until it answers, the estimate is shown.
  useEffect(() => {
    if (lineas.length === 0) {
      setCotizada(null);
      return undefined;
    }
    let vigente = true;
    const guardar = (respuesta: RespuestaCotizacion | null) => vigente && setCotizada({ de: lineas, respuesta });
    const espera = setTimeout(() => {
      api
        .cotizar(lineas, moneda)
        .then(guardar)
        .catch(() => guardar(null));
    }, 250);
    return () => {
      vigente = false;
      clearTimeout(espera);
    };
  }, [lineas, api, moneda]);

  const respuesta = cotizada?.respuesta ?? null;
  const alDia = cotizada?.de === lineas;
  const ultima = respuesta && !('refused' in respuesta) ? respuesta : null;
  // The quote from before a change says nothing of this ticket: until the new one arrives the
  // pesos are estimated here, and the dollars wait.
  const servidor = alDia ? ultima : null;
  // A line still being typed is not worth a sentence: its field already says it.
  const rechazo = alDia && respuesta && 'refused' in respuesta && lineas.every((l) => estimarLinea(l) !== null) ? respuesta.refused : '';
  // A line without a readable amount has no price yet: there is no total to show nor to charge.
  const sinTotal = rechazo !== '' || (!servidor && lineas.some((l) => estimarLinea(l) === null));
  const avisos = servidor?.checks || [];
  const { subtotal, rebaja, total } = useMemo(() => cuentas(lineas, servidor), [lineas, servidor]);
  const dolares = ultima?.total_usd ? (servidor?.total_usd ? formatearDolares(servidor.total_usd) : '…') : null;
  /** What the customer hands over, in the currency of the ticket. */
  const aCobrar = (moneda === 'USD' && dolares) || formatearDinero(total);

  const buscar = () => buscador.current?.querySelector('input')?.focus();

  const agregar = (linea: Omit<LineaTicket, 'clave'>) => {
    contador.current += 1;
    setLineas((previas) => [...previas, { ...linea, clave: `l${contador.current}` }]);
    setElegido(null);
    setTextoProducto('');
    // Ready for the next product. A finger would get the keyboard of the phone over the ticket.
    if (!window.matchMedia?.('(pointer: coarse)').matches) buscar();
  };

  const cambiarCantidad = (clave: string, amount: string) =>
    setLineas((previas) => previas.map((l) => (l.clave === clave ? { ...l, amount } : l)));

  useEffect(() => {
    if (enfocar) buscar();
  }, [enfocar]);

  const cobrar = async (revisado = false) => {
    setErrores({});
    setRevisar(null);
    if (avisos.length && !revisado) {
      setRevisar(avisos);
      return;
    }
    const fecha = new Date();
    const enPapel = (cotizacion: CotizacionServidor | null, sinPagar: boolean): VentaImpresa => {
      const papel = cuentas(lineas, cotizacion);
      return {
        fecha,
        cliente: nombre.trim(),
        pago: config.payments.find(([clave]) => clave === pago)?.[1] ?? pago,
        entrega: config.deliveries.find(([clave]) => clave === entrega)?.[1] ?? entrega,
        direccion: esEnvio ? direccion.trim() : '',
        lineas: lineas.map((l, i) => {
          const de = cotizacion?.lines[i];
          const importe = de ? enPesos(enCentavos(de.line_total_mxn) + enCentavos(de.discount_mxn)) : estimarDeLista(l);
          return { clave: l.clave, texto: `${describirCantidad(l)} ${l.producto.name}`, importe };
        }),
        descuento: papel.rebaja,
        total: papel.total,
        dolares: (moneda === 'USD' && cotizacion?.total_usd) || null,
        porCobrar: sinPagar
      };
    };
    // While the store answers: for these very lines, a quote one step behind does not count.
    setVenta(enPapel(servidor, porCobrar));
    const resultado = await api.cobrar({
      sale_key: claveDeVenta,
      lines: lineasParaServidor(lineas),
      customer_name: nombre,
      customer_phone: telefono,
      delivery_type: entrega,
      delivery_address: esEnvio ? direccion : '',
      channel: canal,
      payment_method: pago,
      notes: notas,
      ...cuerpoDePuntos(telefono, puntos),
      ...cuerpoDeCuenta(cuentaWeb?.found ? cuentaWeb.token : null, cuentaConfirmada),
      currency: moneda,
      reviewed: revisado
    });
    if (!resultado.ok) {
      setVenta(null);
      setErrores(resultado.errors);
      if (resultado.checks) setRevisar(resultado.checks);
      return;
    }
    // The paper comes out with what the server answered: its numbers, and whether it is paid.
    setVenta(enPapel(resultado.quote ?? servidor, resultado.paid === false));
    if (resultado.points) {
      const enEspera = resultado.paid === false ? puntosEnEspera(resultado.points) : null;
      setAviso(enEspera ?? mensajeDePuntos(resultado.points, telefono, cuentaWeb?.found && cuentaConfirmada ? cuentaWeb.masked_name : null));
    }
    const codigo = codigoDe(resultado.order_url);
    setPedido({ url: resultado.order_url, folio: resultado.folio ?? codigo, codigo });
  };

  const cuenta = lineas.length;

  return (
    <div className="caja">
      <section ref={buscador} className="caja-producto vidrio-suave flex min-w-0 flex-col gap-4 p-4 lg:p-6" aria-labelledby="caja-producto">
        <Titulo id="caja-producto">Producto</Titulo>
        <Combobox
          etiqueta="Buscar producto"
          placeholder="Escribe el nombre del corte"
          inputMode="search"
          texto={textoProducto}
          onTexto={(t) => {
            setTextoProducto(t);
            setElegido(null);
          }}
          items={productos}
          clave={(p) => p.id}
          vacio="No hay productos con ese nombre."
          onElegir={(p) => {
            setElegido(p);
            setTextoProducto(p.name);
          }}
          renderItem={(p) => (
            <span className="flex items-baseline justify-between gap-3">
              <span>{p.name}</span>
              <span className="tabular-nums text-meta text-text-muted">
                <Precio hoy={p.price_per_kg} antes={p.list_price} /> / {p.unit_label}
              </span>
            </span>
          )}
        />
        {elegido ? (
          <Configurador key={elegido.id} producto={elegido} onAgregar={agregar} onCancelar={() => setElegido(null)} />
        ) : (
          <div className="caja-vacio" aria-hidden="true">
            <Search size={28} />
            <p>Busca un corte por su nombre y elige cómo se vende: por peso, por precio o por pieza.</p>
          </div>
        )}
      </section>

      <section className="caja-ticket vidrio flex min-w-0 flex-col gap-5 p-4 lg:p-6" aria-labelledby="caja-ticket">
        <header className="flex items-center justify-between gap-3">
          <Titulo id="caja-ticket">Ticket</Titulo>
          <span className="caja-contador tabular-nums">
            {cuenta}
            <span className="sr-only"> {cuenta === 1 ? 'producto' : 'productos'}</span>
          </span>
        </header>

        {cuenta === 0 ? (
          <div className="caja-vacio caja-vacio--ticket">
            <Receipt aria-hidden="true" size={28} />
            <p className="text-ui">El ticket está vacío. Busca un producto para empezar.</p>
          </div>
        ) : (
          <ul role="list" className="flex flex-col gap-2" aria-label="Productos del ticket">
            {lineas.map((l, i) => {
              const importe = estimarLinea(l);
              // The server's amount once it answers for these very lines: it is what adds up to the total.
              const cerrada = servidor?.lines[i];
              const hoy = cerrada?.line_total_mxn ?? importe;
              const antes = cerrada ? enPesos(enCentavos(cerrada.line_total_mxn) + enCentavos(cerrada.discount_mxn)) : estimarDeLista(l);
              return (
                <li key={l.clave} className="caja-linea">
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold">{l.producto.name}</p>
                    <p className="text-meta text-text-muted tabular-nums">
                      {describirCantidad(l)} · {ETIQUETA_MODO[l.mode]}
                    </p>
                    {l.note ? <p className="truncate text-meta text-text-muted">Nota: {l.note}</p> : null}
                  </div>
                  <input
                    aria-label={`Cantidad de ${l.producto.name}`}
                    className={cn('caja-campo caja-campo--cantidad tabular-nums', importe === null && 'caja-campo--error')}
                    inputMode="decimal"
                    value={l.amount}
                    onChange={(e) => cambiarCantidad(l.clave, e.target.value)}
                  />
                  <span className="caja-importe tabular-nums">{hoy === null ? '—' : <Precio hoy={hoy} antes={antes} />}</span>
                  <button
                    type="button"
                    className="boton-vidrio caja-boton-icono"
                    aria-label={`Quitar ${l.producto.name}`}
                    onClick={() => setLineas((previas) => previas.filter((x) => x.clave !== l.clave))}
                  >
                    <Trash2 aria-hidden="true" size={18} />
                  </button>
                </li>
              );
            })}
          </ul>
        )}
        <MensajeError texto={errores.lines || rechazo} />
        {avisos.length ? (
          <ul role="status" className="caja-avisos">
            {avisos.map((aviso) => (
              <li key={aviso}>{aviso}</li>
            ))}
          </ul>
        ) : null}

        <dl className="caja-totales">
          <div>
            <dt>Subtotal</dt>
            <dd className="tabular-nums" data-testid="subtotal">
              {formatearDinero(subtotal)}
            </dd>
          </div>
          {rebaja ? (
            <div>
              <dt>Descuento</dt>
              <dd className="tabular-nums" data-testid="descuento">
                -{formatearDinero(rebaja)}
              </dd>
            </div>
          ) : null}
          <div className="caja-totales__total">
            <dt>Total</dt>
            <dd className="tabular-nums" aria-live="polite" data-testid="total">
              {sinTotal ? '—' : `${formatearDinero(total)} MXN`}
            </dd>
          </div>
          {dolares ? (
            <div>
              <dt>En dólares</dt>
              <dd className="tabular-nums" data-testid="total-usd">
                {dolares}
              </dd>
            </div>
          ) : null}
        </dl>
        {cotizada && respuesta === null ? <p className="-mt-3 text-meta text-text-muted">Total estimado; el servidor lo confirma al {porCobrar ? 'guardar' : 'cobrar'}.</p> : null}

        <fieldset className="caja-grupo">
          <legend className="caja-grupo__titulo">Cliente · con el teléfono basta</legend>
          <div className="flex flex-col gap-3">
            <div>
              <Combobox
                etiqueta="Teléfono"
                inputMode="tel"
                placeholder="444 123 4567"
                texto={telefono}
                onTexto={cambiarTelefono}
                items={clientes}
                clave={(c: ClienteCaja) => `${c.name}|${c.phone}`}
                onElegir={(c) => {
                  setNombre(c.name);
                  cambiarTelefono(c.phone);
                }}
                renderItem={(c: ClienteCaja) => (
                  <span className="flex items-center gap-3">
                    <span aria-hidden="true" className="grid size-8 place-items-center rounded-pill bg-surface-3 text-meta font-semibold">
                      {iniciales(c.name)}
                    </span>
                    <span className="flex flex-col">
                      <span>{c.name}</span>
                      <span className="tabular-nums text-meta text-text-muted">{c.phone}</span>
                    </span>
                  </span>
                )}
              />
              <MensajeError texto={errores.customer_phone} />
            </div>
            <label className="flex flex-col gap-1.5">
              <span className="caja-etiqueta">Nombre</span>
              <input className="caja-campo" maxLength={120} value={nombre} onChange={(e) => setNombre(e.target.value)} />
              <MensajeError texto={errores.customer_name} />
            </label>
            <label className={cn('caja-puntos', !hayTelefono && 'caja-puntos--apagado')}>
              <input type="checkbox" className="size-5" checked={puntos && hayTelefono} disabled={!hayTelefono} onChange={(e) => setPuntos(e.target.checked)} />
              <span>¿Quiere sus puntos?</span>
              {hayTelefono ? null : <span className="text-meta text-text-muted">Escribe el teléfono de 10 dígitos</span>}
            </label>
            <div className="flex flex-col gap-2">
              <span className="caja-etiqueta">Identificador de usuario</span>
              <span className="text-meta text-text-muted">Busca su cuenta web con el teléfono de arriba</span>
              <button type="button" className="caja-opcion self-start" disabled={!hayTelefono || buscandoCuenta} onClick={buscarCuenta}>
                Buscar cuenta
              </button>
              {cuentaWeb?.found ? (
                <>
                  <p role="status">Cuenta web: {cuentaWeb.masked_name} — confírmalo con el cliente</p>
                  <label className="caja-puntos">
                    <input type="checkbox" className="size-5" checked={cuentaConfirmada} onChange={(e) => setCuentaConfirmada(e.target.checked)} />
                    <span>El cliente confirmó que es su cuenta</span>
                  </label>
                </>
              ) : cuentaWeb ? (
                <>
                  <p role="status" className="text-meta text-text-muted">Sin cuenta web: los puntos quedan en el teléfono</p>
                  <Registro nombre={nombre} telefono={telefono} privacidad={config.privacy} registrar={api.registrarCliente} onNombre={setNombre} />
                </>
              ) : busquedaFallida ? (
                <p role="alert" className="text-meta text-text-muted">No se pudo buscar la cuenta. Vuelve a intentarlo; mientras, los puntos quedan en el teléfono.</p>
              ) : null}
            </div>
          </div>
        </fieldset>

        <fieldset className="caja-grupo">
          <legend className="caja-grupo__titulo">Entrega</legend>
          <div role="radiogroup" aria-label="Entrega" className="flex flex-wrap gap-2">
            {config.deliveries.map(([valor, etiqueta]) => (
              <button key={valor} type="button" role="radio" aria-checked={entrega === valor} className="caja-opcion" onClick={() => setEntrega(valor)}>
                {etiqueta}
              </button>
            ))}
          </div>
          {esEnvio ? (
            <label className="flex flex-col gap-1.5">
              <span className="caja-etiqueta">Dirección de entrega</span>
              <input className="caja-campo" maxLength={2000} value={direccion} onChange={(e) => setDireccion(e.target.value)} />
              <MensajeError texto={errores.delivery_address} />
            </label>
          ) : null}
        </fieldset>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="flex flex-col gap-1.5">
            <span className="caja-etiqueta">Canal</span>
            <select className="caja-campo" value={canal} onChange={(e) => setCanal(e.target.value)}>
              {config.channels.map(([valor, etiqueta]) => (
                <option key={valor} value={valor}>
                  {etiqueta}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1.5">
            <span className="caja-etiqueta">Pago</span>
            <select className="caja-campo" value={pago} onChange={(e) => setPago(e.target.value)}>
              <option value="">Sin indicar</option>
              {config.payments.map(([valor, etiqueta]) => (
                <option key={valor} value={valor}>
                  {etiqueta}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label className="flex flex-col gap-1.5">
          <span className="caja-etiqueta">Notas</span>
          <textarea className="caja-campo py-3" rows={2} maxLength={500} value={notas} onChange={(e) => setNotas(e.target.value)} />
          <MensajeError texto={errores.notes} />
        </label>
      </section>

      {revisar ? <Revision avisos={revisar} importe={aCobrar} porCobrar={porCobrar} onCorregir={() => setRevisar(null)} onCobrar={() => cobrar(true)} /> : null}

      {venta ? <Impresora venta={venta} tienda={config.store} pedido={pedido} aviso={aviso} onVerPedido={alCobrar} onTerminar={onTerminar} /> : null}

      <div className="caja-barra-pago vidrio" data-testid="barra-pago">
        <p className="caja-barra-pago__cuenta tabular-nums">
          {cuenta} {cuenta === 1 ? 'producto' : 'productos'}
        </p>
        <button type="button" className="boton-vidrio boton-vidrio--primario caja-cobrar" disabled={cuenta === 0 || venta !== null || sinTotal} onClick={() => cobrar()}>
          {venta ? (porCobrar ? 'Guardando…' : 'Cobrando…') : porCobrar ? 'Guardar pedido' : sinTotal ? 'Cobrar' : `Cobrar ${aCobrar}`}
        </button>
      </div>
    </div>
  );
}
