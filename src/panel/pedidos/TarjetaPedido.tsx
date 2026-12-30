import { cn } from '../comun/cn';
import { Icono } from '../comun/iconos';
import { AvatarIniciales } from './AvatarIniciales';
import type { Estado, Movimiento, Pedido } from './tipos';

interface Props {
  pedido: Pedido;
  movimientos: Movimiento[];
  /** The buttons are the way to move a card without dragging (touch, switch access, no mouse). */
  onMover?: (pedido: Pedido, destino: Estado) => void;
  bloqueado?: boolean;
}

const PESOS = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' });

function abrirTicket(id: string) {
  const dialogo = document.getElementById(`pedido-${id}`);
  if (dialogo instanceof HTMLDialogElement) dialogo.showModal();
}

/**
 * One order, short enough for five or more to fit in a column: who and how much, what to cut, how
 * it leaves and how long it has been there, and the button that moves it on. A late card is tinted
 * and says so in a solid chip; it never gets a red border.
 * The list item around it belongs to the kanban (it carries the drag handle and its transform).
 */
export function TarjetaPedido({ pedido, movimientos, onMover, bloqueado }: Props) {
  const aDomicilio = pedido.deliveryType === 'delivery';
  const entrega = aDomicilio ? 'Domicilio' : 'Recoger en tienda';
  const enEtapa = pedido.stageAgo ? `${pedido.statusLabel} desde hace ${pedido.stageAgo}. ` : '';
  const edad = `${enEtapa}Pagado hace ${pedido.paidAgo}.`;
  const ticket = (
    <button type="button" data-ver-ticket className="tp__ticket" aria-label="Ver ticket" title="Ver ticket" onClick={() => abrirTicket(pedido.id)}>
      <Icono nombre="ticket" />
    </button>
  );
  return (
    <article data-tarjeta className={cn('tp vidrio-suave', pedido.late && 'tarjeta-atrasada')}>
      <div className="tp__fila">
        <a href={pedido.detailUrl} className="tp__cliente">
          {pedido.customer}
        </a>
        <span className="tabular-nums">{PESOS.format(Number(pedido.total))}</span>
      </div>
      {pedido.summary ? <p className="tp__productos">{pedido.summary}</p> : null}
      <div data-testid="tarjeta-datos" className="tp__datos">
        <span className="chip" title={entrega}>
          <Icono nombre={aDomicilio ? 'camion' : 'bolsa'} />
          <span className="tp__entrega">{entrega}</span>
        </span>
        {pedido.late ? (
          <span data-late className="chip chip--atrasado" title={`Era para el ${pedido.promised}. ${edad}`}>
            <span>Atrasado</span>
            <time dateTime={pedido.createdAt}>{pedido.paidAgo}</time>
          </span>
        ) : (
          <time className="chip" dateTime={pedido.createdAt} title={edad}>
            hace {pedido.stageAgo || pedido.paidAgo}
          </time>
        )}
        {pedido.secondBatch ? <span className="chip chip--lote">Segundo lote</span> : null}
        <span className="tp__numero tabular-nums">
          #{pedido.folio}
          {pedido.folioDay ? ` · ${pedido.folioDay}` : null}
        </span>
        {movimientos.length === 0 ? ticket : null}
      </div>
      {pedido.assignee ? <AvatarIniciales despachador={pedido.assignee} /> : null}
      {movimientos.length > 0 ? (
        <div className="tp__acciones">
          {movimientos.map((movimiento) => (
            <button
              key={movimiento.to}
              type="button"
              disabled={bloqueado}
              onClick={() => onMover?.(pedido, movimiento.to)}
              className="tp__mover"
            >
              <span>{movimiento.label}</span>
              <Icono nombre="flecha" />
            </button>
          ))}
          {ticket}
        </div>
      ) : null}
    </article>
  );
}
