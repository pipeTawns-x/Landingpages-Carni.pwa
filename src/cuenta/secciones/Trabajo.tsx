import { Cargando, Fallo } from '../Estados';
import { diaYHora } from '../formato';
import { useTrabajo } from '../hooks';

/** The orders assigned to whoever works in the store: what to prepare and when, never money. */
export function Trabajo(): JSX.Element {
  const trabajo = useTrabajo();

  if (trabajo.estado === 'cargando') return <Cargando />;
  if (trabajo.estado === 'error') return <Fallo falla={trabajo.falla} reintentar={trabajo.recargar} />;
  if (!trabajo.datos.pedidos.length) return <p className="mi-cuenta__vacio">No tienes pedidos asignados.</p>;

  return (
    <div className="mi-cuenta__tarjetas">
      {trabajo.datos.pedidos.map((pedido) => (
        <article key={pedido.id} className="mi-cuenta__tarjeta">
          <p className="mi-cuenta__renglon">
            <strong>Pedido {pedido.folio}</strong>
            <span>{pedido.estado}</span>
          </p>
          <p>{pedido.entrega ? `Entrega: ${diaYHora(pedido.entrega)}` : 'Sin hora de entrega'}</p>
          <p className="mi-cuenta__nota">{pedido.tipo}</p>
          <ul>
            {pedido.articulos.map((articulo, n) => (
              // Plain texts with no id, in a list that never changes on screen.
              <li key={`${pedido.id}-${n}`}>{articulo}</li>
            ))}
          </ul>
          {pedido.telefono ? <p className="mi-cuenta__nota">Teléfono {pedido.telefono}</p> : null}
        </article>
      ))}
    </div>
  );
}
