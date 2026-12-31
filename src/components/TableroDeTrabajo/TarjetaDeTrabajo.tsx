import { useId, useState, type FormEvent, type ReactNode } from 'react';
import { motion } from 'motion/react';
import type { PedidoDeTrabajo } from './tipos';

const ZONA = 'America/Mexico_City';
const HORA = new Intl.DateTimeFormat('es-MX', { timeZone: ZONA, hour: 'numeric', minute: '2-digit', hour12: false });
const DIA = new Intl.DateTimeFormat('en-CA', { timeZone: ZONA });
const DIA_CORTO = new Intl.DateTimeFormat('es-MX', { timeZone: ZONA, weekday: 'short', day: 'numeric' });

/** «14:30» today, «vie 2, 11:00» another day. */
export function paraCuando(entrega: string, ahora = new Date()): string {
  const fecha = new Date(entrega);
  if (Number.isNaN(fecha.getTime())) return '';
  const hora = HORA.format(fecha);
  return DIA.format(fecha) === DIA.format(ahora) ? hora : `${DIA_CORTO.format(fecha).replace(/[.,]/g, '')}, ${hora}`;
}

const Trazo = ({ d }: { d: string }): JSX.Element => (
  <svg className="trabajo__icono" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={d} />
  </svg>
);
const FLECHA = 'M5 12h14M13 6l6 6-6 6';
const BOLSA = 'M6 8h12l1 12H5L6 8ZM9 8V6.5a3 3 0 0 1 6 0V8';
const MOTO = 'M5.5 19a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5ZM18.5 19a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5ZM8 16.5h5l3-6h-3M16 14.2 13.8 6H11M5.5 14 8 10.5h5';
const TELEFONO = 'M5 4h4l1.5 5-2.5 1.5a11 11 0 0 0 5.5 5.5L15 13.5l5 1.5v4a1.5 1.5 0 0 1-1.6 1.5A16 16 0 0 1 3.5 5.6 1.5 1.5 0 0 1 5 4Z';

interface Props {
  pedido: PedidoDeTrabajo;
  /** On a phone the card is pushed to the right to move it on; elsewhere the kanban drags it. */
  desliza: boolean;
  ocupada: boolean;
  /** The one that is asking for the code of the customer. */
  pidiendo: boolean;
  alMover: (pedido: PedidoDeTrabajo, codigo?: string) => Promise<boolean>;
  alPedirCodigo: (id: string | null) => void;
}

/**
 * One order for the hands that work it: its number, for when, what to cut and how it leaves, in
 * letters to be read at arm's length. The door and the phone come only on the way to it.
 */
export function TarjetaDeTrabajo({ pedido, desliza, ocupada, pidiendo, alMover, alPedirCodigo }: Props): JSX.Element {
  const { mueve } = pedido;
  const cuando = paraCuando(pedido.entrega);
  const seguir = () => {
    if (pedido.pide_codigo) alPedirCodigo(pedido.id);
    else void alMover(pedido);
  };
  return (
    <Deslizable texto={mueve?.texto} activo={desliza && Boolean(mueve) && !ocupada && !pidiendo} alSoltar={seguir}>
      <article className="labor" data-atrasado={pedido.atrasado ? '' : undefined} aria-busy={ocupada || undefined}>
        <header className="labor__cabeza">
          <h4 className="labor__folio">
            <span className="visually-hidden">Pedido </span>
            #{pedido.folio}
            {pedido.dia ? <small>· {pedido.dia}</small> : null}
          </h4>
          {cuando ? (
            <time className="labor__hora" dateTime={pedido.entrega}>
              {pedido.atrasado ? `Atrasado, era ${cuando}` : `Para las ${cuando}`}
            </time>
          ) : null}
        </header>
        <Articulos pedido={pedido} palomear={pedido.mueve?.a === 'ready'} />
        {pedido.nota ? <p className="labor__nota">{pedido.nota}</p> : null}
        {/* The door and the phone are the server's to give: `_card` in cuentas/tablero.py sends them only to
            who carries the order and only while it is on the road. On every other stage `direccion` is empty
            and the phone comes masked, so there is nothing to draw nor to call. */}
        {pedido.direccion ? <p className="labor__direccion">{pedido.direccion}</p> : null}
        <p className="labor__sale">
          <Trazo d={pedido.tipo === 'delivery' ? MOTO : BOLSA} />
          {pedido.tipo === 'delivery' ? 'Para envío' : 'Para recoger'}
        </p>
        {pedido.direccion && pedido.telefono ? (
          <a className="labor__llamar" href={`tel:${pedido.telefono.replace(/[^\d+]/g, '')}`}>
            <Trazo d={TELEFONO} />
            Llamar
          </a>
        ) : null}
        {pidiendo ? (
          <Codigo pedido={pedido} ocupada={ocupada} alEntregar={(codigo) => alMover(pedido, codigo)} alCerrar={() => alPedirCodigo(null)} />
        ) : mueve ? (
          <button type="button" className="labor__boton" disabled={ocupada} onClick={seguir}>
            {mueve.texto}
            <Trazo d={FLECHA} />
          </button>
        ) : null}
      </article>
    </Deslizable>
  );
}

/** What the order carries. While it is being prepared, each line can be ticked off by hand. */
function Articulos({ pedido, palomear }: { pedido: PedidoDeTrabajo; palomear: boolean }): JSX.Element {
  const [hechos, setHechos] = useState<ReadonlySet<number>>(new Set());
  if (!palomear) {
    return (
      <ul className="labor__articulos">
        {pedido.articulos.map((articulo, n) => (
          <li key={`${pedido.id}-${n}`}>{articulo}</li>
        ))}
      </ul>
    );
  }
  const cambiar = (n: number) =>
    setHechos((ya) => {
      const otros = new Set(ya);
      if (!otros.delete(n)) otros.add(n);
      return otros;
    });
  return (
    <ul className="labor__articulos">
      {pedido.articulos.map((articulo, n) => (
        <li key={`${pedido.id}-${n}`}>
          <label className="labor__paloma">
            <input type="checkbox" checked={hechos.has(n)} onChange={() => cambiar(n)} />
            <span>{articulo}</span>
          </label>
        </li>
      ))}
    </ul>
  );
}

interface CodigoProps {
  pedido: PedidoDeTrabajo;
  ocupada: boolean;
  alEntregar: (codigo: string) => Promise<boolean>;
  alCerrar: () => void;
}

/** The six digits the customer says at the door. */
function Codigo({ pedido, ocupada, alEntregar, alCerrar }: CodigoProps): JSX.Element {
  const [codigo, setCodigo] = useState('');
  const campo = useId();
  async function entregar(evento: FormEvent) {
    evento.preventDefault();
    if (codigo.length === 6 && !(await alEntregar(codigo))) setCodigo('');
  }
  return (
    <form className="labor__codigo" onSubmit={(evento) => void entregar(evento)}>
      <label htmlFor={campo}>Código de la clienta</label>
      <input
        id={campo}
        className="labor__digitos"
        value={codigo}
        onChange={(evento) => setCodigo(evento.target.value.replace(/\D/g, '').slice(0, 6))}
        inputMode="numeric"
        autoComplete="off"
        placeholder="000000"
        aria-describedby={`${campo}-ayuda`}
        // The person just asked for this field.
        autoFocus
      />
      <small id={`${campo}-ayuda`}>Pídeselo al entregar el pedido {pedido.folio}.</small>
      <div className="labor__par">
        <button type="submit" className="labor__boton" disabled={ocupada || codigo.length !== 6}>
          Entregar
        </button>
        <button type="button" className="labor__boton labor__boton--claro" onClick={alCerrar}>
          Todavía no
        </button>
      </div>
    </form>
  );
}

const LEJOS_PX = 110;

function Deslizable({ texto, activo, alSoltar, children }: { texto?: string; activo: boolean; alSoltar: () => void; children: ReactNode }): JSX.Element {
  if (!activo) return <>{children}</>;
  return (
    <div className="desliza">
      <span className="desliza__fondo" aria-hidden="true">
        {texto}
        <Trazo d={FLECHA} />
      </span>
      <motion.div
        className="desliza__encima"
        drag="x"
        dragDirectionLock
        dragSnapToOrigin
        dragConstraints={{ left: 0, right: 0 }}
        dragElastic={{ left: 0, right: 0.7 }}
        onDragEnd={(_evento, { offset }) => {
          if (offset.x > LEJOS_PX) alSoltar();
        }}
      >
        {children}
      </motion.div>
    </div>
  );
}
