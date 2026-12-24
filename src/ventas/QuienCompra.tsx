/**
 * Quién compra en el periodo: cuántos clientes son nuevos y cuántos ya habían comprado, cómo reciben
 * su pedido, cuánto gastan en cada compra y cuánto se les devolvió. A un cliente lo identifica su
 * teléfono, que se queda en el servidor: aquí solo llegan las cuentas.
 */
import { m } from 'motion/react';
import { formatearDinero, formatearPedidos } from './formato';
import { CURVA } from './movimiento';
import { enQuePeriodo } from './temporalidad';
import { Titulo } from './Titulo';
import type { Ventas } from './tipos';

interface QuienCompraProps {
  ventas: Ventas;
  id: string;
  /** Las clases que dicen dónde va en el tablero. */
  lugar: string;
  /** Si tiene el renglón para ella sola: en una pantalla grande sus tres partes van lado a lado. */
  extendida?: boolean;
}

/** El dibujo de cada forma de entrega: el mostrador, la bolsa que se recoge y el camión. */
const DIBUJOS: Readonly<Record<string, string>> = {
  mostrador: 'M4 10h16M5 10l1-5h12l1 5M6 10v9h12v-9M10 19v-5h4v5',
  pickup: 'M6 8h12l1 12H5L6 8ZM9 8V6.5a3 3 0 0 1 6 0V8',
  delivery: 'M3 7h10v9H3zM13 10h4l4 3.5V16h-8M7.5 18.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3ZM17 18.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3Z'
};

function Barra({ parte, color, retraso = 0 }: { parte: number; color: string; retraso?: number }): JSX.Element {
  return (
    <m.span
      className={`block h-full min-w-3 rounded-pill ${color}`}
      initial={{ width: '0%' }}
      animate={{ width: `${parte}%` }}
      transition={{ duration: 0.7, ease: CURVA, delay: retraso }}
    />
  );
}

function Clientes({ ventas }: { ventas: Ventas }): JSX.Element {
  const { nuevos, regresan, sin_telefono: sinTelefono } = ventas.clientes;
  const total = nuevos + regresan;
  if (total === 0) {
    return (
      <p className="text-ui text-text-muted">Ningún pedido trae teléfono, así que no se sabe quién es nuevo y quién regresa.</p>
    );
  }
  const partes = [
    { nombre: 'Nuevos', cuantos: nuevos, color: 'bg-sand' },
    { nombre: 'Ya te habían comprado', cuantos: regresan, color: 'bg-red' }
  ];
  return (
    <div className="flex flex-col gap-3">
      <p className="flex items-baseline gap-2">
        <span className="text-[2.75rem] leading-none font-semibold tracking-[-0.035em] tabular-nums @4xl/tablero:text-[3.25rem]">{total}</span>
        <span className="text-ui text-text-muted">{`${total === 1 ? 'cliente' : 'clientes'} ${enQuePeriodo(ventas)}`}</span>
      </p>
      <span aria-hidden="true" className="flex h-8 gap-0.5">
        {partes.map(({ nombre, cuantos, color }) =>
          cuantos > 0 ? <Barra key={nombre} parte={(cuantos / total) * 100} color={color} /> : null
        )}
      </span>
      <ul role="list" className="flex flex-wrap gap-x-6 gap-y-1 text-ui">
        {partes.map(({ nombre, cuantos, color }) => (
          <li key={nombre} className="flex items-center gap-2">
            <span aria-hidden="true" className={`size-3 rounded-full ${color}`} />
            <span className="text-text-muted">{nombre}</span>
            <span className="font-semibold tabular-nums">{cuantos}</span>
          </li>
        ))}
      </ul>
      {sinTelefono > 0 ? (
        <p className="text-meta text-text-muted">
          {`${formatearPedidos(sinTelefono)} ${sinTelefono === 1 ? 'llegó' : 'llegaron'} sin teléfono, así que no se sabe de quién ${sinTelefono === 1 ? 'es' : 'son'}.`}
        </p>
      ) : null}
    </div>
  );
}

/** La línea que separa una parte de la anterior: arriba o, si van lado a lado, a su izquierda. */
const SEPARADA = 'border-t border-border pt-4';
const SEPARADA_AL_LADO = `${SEPARADA} @4xl/tablero:border-t-0 @4xl/tablero:border-l @4xl/tablero:pt-0 @4xl/tablero:pl-6`;

export function QuienCompra({ ventas, id, lugar, extendida = false }: QuienCompraProps): JSX.Element {
  const { entregas, reembolsos, compra_promedio_mxn: promedio, totales } = ventas;
  const separada = extendida ? SEPARADA_AL_LADO : SEPARADA;
  return (
    <section
      aria-labelledby={id}
      className={`flex min-w-0 flex-col gap-4 vidrio p-4 @4xl/tablero:p-6 ${extendida ? '@4xl/tablero:grid @4xl/tablero:grid-cols-3 @4xl/tablero:gap-6' : ''} ${lugar}`}
    >
      <Titulo id={id} corto="Clientes" className={`${extendida ? '@4xl/tablero:col-span-3' : ''}`}>
        ¿Quién te compra?
      </Titulo>
      <Clientes ventas={ventas} />
      <div className={`flex flex-col gap-3 ${separada}`}>
        <h4 id={`${id}-entrega`} className="text-ui font-semibold">
          ¿Cómo lo reciben?
        </h4>
        <ul role="list" aria-labelledby={`${id}-entrega`} className="flex flex-col gap-2.5">
          {entregas.map(({ tipo, nombre, pedidos }, indice) => (
            <li key={tipo} className="flex items-center gap-3">
              <span aria-hidden="true" className="grid size-9 shrink-0 place-items-center rounded-control bg-surface-3 text-sand">
                <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
                  <path d={DIBUJOS[tipo] ?? DIBUJOS.pickup} />
                </svg>
              </span>
              <span className="flex min-w-0 flex-1 flex-col gap-1">
                <span className="flex items-baseline justify-between gap-3 text-ui leading-tight">
                  <span className="truncate">{nombre}</span>
                  <span className="font-semibold tabular-nums">{pedidos}</span>
                </span>
                <span aria-hidden="true" className="rayado block h-2.5 overflow-hidden rounded-pill bg-surface-1">
                  <Barra parte={(pedidos / totales.pedidos) * 100} color="bg-chart-quiet" retraso={indice * 0.05} />
                </span>
              </span>
            </li>
          ))}
        </ul>
      </div>
      <dl className={`mt-auto grid grid-cols-2 gap-4 ${extendida ? '@4xl/tablero:mt-0 @4xl/tablero:content-start' : ''} ${separada}`}>
        <div className="flex flex-col gap-1">
          <dt className="text-meta text-text-muted">Compra promedio</dt>
          <dd className="text-titulo leading-none font-semibold tabular-nums">{promedio === null ? '—' : formatearDinero(promedio)}</dd>
        </div>
        <div className="flex flex-col gap-1">
          <dt className="text-meta text-text-muted">Reembolsado</dt>
          <dd className="text-titulo leading-none font-semibold tabular-nums">{formatearDinero(reembolsos.importe_mxn)}</dd>
          {reembolsos.cuantos > 0 ? (
            <dd className="text-meta text-text-muted">{`${reembolsos.cuantos} ${reembolsos.cuantos === 1 ? 'reembolso' : 'reembolsos'}`}</dd>
          ) : null}
        </div>
      </dl>
    </section>
  );
}
