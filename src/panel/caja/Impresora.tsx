import { useEffect, useMemo, useRef, useState } from 'react';
import { motion, useReducedMotion } from 'motion/react';
import { ArrowRight, Printer } from 'lucide-react';
import { formatearDolares } from '@src/ventas/formato';
import { codigo39 } from './codigoDeBarras';
import type { DatosTienda } from './tipos';

/** The copy of a sale that goes on paper: it does not change after the charge. */
export interface VentaImpresa {
  fecha: Date;
  cliente: string;
  pago: string;
  entrega: string;
  /** Where it goes, when it is a delivery. */
  direccion: string;
  lineas: Array<{ clave: string; texto: string; importe: string | null }>;
  descuento: string | null;
  total: string;
  /** What was charged in dollars, when the ticket was in dollars. */
  dolares?: string | null;
  /** The order is saved and not paid yet (WhatsApp): the paper does not thank for a purchase. */
  porCobrar?: boolean;
}

/** The order the store registered: `folio` is what people say («14»), `codigo` is never repeated. */
export interface PedidoImpreso {
  url: string;
  folio: string;
  codigo: string;
}

interface Props {
  venta: VentaImpresa;
  tienda: DatosTienda;
  /** The order once the server registered it; null while it is charging. */
  pedido: PedidoImpreso | null;
  /** What happened with the points of the customer, when there were any. */
  aviso?: string;
  onVerPedido: (url: string) => void;
  onTerminar: () => void;
}

type Fase = 'cobrando' | 'imprimiendo' | 'lista' | 'arrancado';

const ESTADO: Record<Fase, string> = {
  cobrando: 'Cobrando',
  imprimiendo: 'Imprimiendo',
  lista: 'Jala el ticket',
  arrancado: 'Gracias'
};
/** The device lands first, then the paper starts: one step per line. */
const ENTRADA_MS = 260;
const PASO_MS = 140;
const JALON = 56;

const FECHA = new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Mexico_City' });
const PESOS = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' });

/** The paper goes out line by line: it moves, waits a moment and moves again. */
export function avanceDelPapel(renglones: number): { y: string[]; times: number[] } {
  const y = ['-101%'];
  const times = [0];
  for (let n = 1; n <= renglones; n += 1) {
    const alto = `${(-101 * (renglones - n)) / renglones}%`;
    y.push(alto, alto);
    times.push((n - 0.45) / renglones, n / renglones);
  }
  return { y, times };
}

function Barras({ codigo }: { codigo: string }): JSX.Element | null {
  const dibujo = useMemo(() => codigo39(codigo), [codigo]);
  if (!dibujo) return null;
  return (
    <svg className="papel__barras" viewBox={`0 0 ${dibujo.ancho} 26`} preserveAspectRatio="none" shapeRendering="crispEdges" aria-hidden="true">
      {dibujo.barras.map((barra) => (
        <rect key={barra.x} x={barra.x} width={barra.ancho} height="26" />
      ))}
    </svg>
  );
}

/**
 * The little printer of the counter: it shows while the sale is charged, feeds the ticket out line
 * by line once the order exists, and the paper can be torn off by pulling it. Every step has a
 * button too, and none of them waits for the animation: the next customer is already in line.
 */
export function Impresora({ venta, tienda, pedido, aviso, onVerPedido, onTerminar }: Props): JSX.Element {
  const dialogo = useRef<HTMLDialogElement>(null);
  const siguiente = useRef<HTMLButtonElement>(null);
  const quieto = useReducedMotion();
  const [fase, setFase] = useState<Fase>('cobrando');
  // A long ticket goes past the window: there the finger scrolls it, so it cannot be pulled.
  const [cabe, setCabe] = useState(true);
  const renglones = venta.lineas.length + (venta.dolares ? 10 : 9);
  const registrada = pedido !== null;
  const titulo = venta.porCobrar
    ? registrada ? 'Pedido guardado' : 'Guardando el pedido'
    : registrada ? 'Venta registrada' : 'Cobrando la venta';

  useEffect(() => {
    const ventana = dialogo.current;
    if (ventana?.showModal) ventana.showModal();
    else ventana?.setAttribute('open', '');
  }, []);

  useEffect(() => {
    if (!registrada) return undefined;
    const ventana = dialogo.current;
    if (ventana) setCabe(ventana.scrollHeight <= ventana.clientHeight);
    siguiente.current?.focus({ preventScroll: true });
    if (quieto) {
      setFase('lista');
      return undefined;
    }
    setFase('imprimiendo');
    const fin = setTimeout(() => setFase((actual) => (actual === 'imprimiendo' ? 'lista' : actual)), ENTRADA_MS + renglones * PASO_MS);
    return () => clearTimeout(fin);
  }, [registrada, quieto, renglones]);

  const impresion = avanceDelPapel(renglones);
  const papel = {
    cobrando: { y: '-101%', rotate: 0 },
    imprimiendo: {
      y: impresion.y,
      rotate: 0,
      transition: { delay: ENTRADA_MS / 1000, duration: (renglones * PASO_MS) / 1000, times: impresion.times, ease: 'linear' as const }
    },
    lista: { y: 0, rotate: 0 },
    arrancado: { y: 22, rotate: 2.2, transition: { type: 'spring' as const, duration: 0.5, bounce: 0.25 } }
  };

  return (
    <dialog
      ref={dialogo}
      className="impresora"
      aria-label={titulo}
      onCancel={(evento) => {
        evento.preventDefault();
        if (registrada) onTerminar();
      }}
    >
      <div className="impresora__cuerpo">
        <div className="impresora__pantalla">
          <p>
            <span>Total</span>
            <strong className="tabular-nums">{venta.dolares ? formatearDolares(venta.dolares) : PESOS.format(Number(venta.total))}</strong>
          </p>
          <p role="status" className="impresora__estado" data-fase={fase}>
            {fase === 'lista' && !cabe ? 'Listo' : fase === 'cobrando' && venta.porCobrar ? 'Guardando' : ESTADO[fase]}
          </p>
        </div>
        <button ref={siguiente} type="button" className="impresora__siguiente" disabled={!registrada} onClick={onTerminar}>
          Nueva venta
        </button>
        <div className="impresora__botones">
          <button type="button" disabled={!registrada} onClick={() => window.print()}>
            <Printer aria-hidden="true" size={18} />
            Imprimir
          </button>
          <button type="button" disabled={!registrada} onClick={() => pedido && onVerPedido(pedido.url)}>
            Ver pedido
            <ArrowRight aria-hidden="true" size={18} />
          </button>
        </div>
        <span className="impresora__ranura" aria-hidden="true" />
      </div>

      <div className="impresora__salida" data-fase={fase} data-jala={fase === 'lista' && cabe ? '' : undefined}>
        <motion.article
          className="papel"
          aria-label="Ticket"
          initial="cobrando"
          animate={fase}
          variants={papel}
          drag={fase === 'lista' && cabe ? 'y' : false}
          dragConstraints={{ top: 0, bottom: 0 }}
          dragElastic={{ top: 0, bottom: 0.55 }}
          onDragEnd={(_, gesto) => {
            if (gesto.offset.y > JALON) setFase('arrancado');
          }}
        >
          <header>
            <p className="papel__tienda">{tienda.name}</p>
            {tienda.lines.map((linea) => (
              <p key={linea}>{linea}</p>
            ))}
            <p>Tel. {tienda.phone}</p>
          </header>
          <dl className="papel__datos">
            <div>
              <dt>Pedido</dt>
              <dd>#{pedido?.folio ?? ''}</dd>
            </div>
            <div>
              <dt>Fecha</dt>
              <dd>{FECHA.format(venta.fecha)}</dd>
            </div>
            {venta.cliente ? (
              <div>
                <dt>Cliente</dt>
                <dd>{venta.cliente}</dd>
              </div>
            ) : null}
            {venta.direccion ? (
              <div>
                <dt>Entregar en</dt>
                <dd>{venta.direccion}</dd>
              </div>
            ) : null}
          </dl>
          <ul role="list">
            {venta.lineas.map((linea) => (
              <li key={linea.clave}>
                <span>{linea.texto}</span>
                <span>{linea.importe === null ? '' : PESOS.format(Number(linea.importe))}</span>
              </li>
            ))}
            {venta.descuento ? (
              <li>
                <span>Descuento</span>
                <span>-{PESOS.format(Number(venta.descuento))}</span>
              </li>
            ) : null}
          </ul>
          <p className="papel__total">
            <span>Total</span>
            <strong>{PESOS.format(Number(venta.total))}</strong>
          </p>
          {venta.dolares ? (
            <p className="papel__dolares">
              <span>En dólares</span>
              <span>{formatearDolares(venta.dolares)}</span>
            </p>
          ) : null}
          <p className="papel__pago">
            {venta.pago}, {venta.entrega.toLowerCase()}
          </p>
          {aviso ? <p className="papel__aviso">{aviso}</p> : null}
          {pedido ? <Barras codigo={pedido.codigo} /> : null}
          <p>{venta.porCobrar ? 'Por cobrar' : 'Gracias por tu compra'}</p>
        </motion.article>
      </div>
    </dialog>
  );
}
