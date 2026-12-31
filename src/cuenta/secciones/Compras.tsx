import { useEffect, useRef, useState } from 'react';
import { Cargando, Fallo } from '../Estados';
import { cantidad, dia, dinero, mesDe } from '../formato';
import { useCompra, useCompras } from '../hooks';
import { Adelante } from '../Iconos';
import type { Compra } from '../tipos';

export function Compras(): JSX.Element {
  const lista = useCompras();
  const [abierta, setAbierta] = useState<string | null>(null);
  const [volviendoDe, setVolviendoDe] = useState<string | null>(null);
  const fin = useRef<HTMLDivElement>(null);
  const tarjetaDejada = useRef<HTMLButtonElement>(null);
  // The observer is set up once per tray; it always calls the latest `mas`.
  const mas = useRef(lista.mas);
  useEffect(() => {
    mas.current = lista.mas;
  });

  useEffect(() => {
    if (abierta || !lista.hayMas || lista.falla || !fin.current || !('IntersectionObserver' in window)) return;
    const ojo = new IntersectionObserver((entradas) => {
      if (entradas.some((e) => e.isIntersecting)) mas.current();
    });
    ojo.observe(fin.current);
    return () => ojo.disconnect();
  }, [abierta, lista.hayMas, lista.falla, lista.compras.length]);

  useEffect(() => {
    if (volviendoDe) tarjetaDejada.current?.focus();
  }, [volviendoDe]);

  if (abierta) {
    return (
      <Detalle
        id={abierta}
        volver={() => {
          setVolviendoDe(abierta);
          setAbierta(null);
        }}
      />
    );
  }
  if (lista.estado === 'cargando') return <Cargando />;
  if (lista.estado === 'error' && lista.falla) return <Fallo falla={lista.falla} reintentar={lista.reintentar} />;
  if (!lista.compras.length) {
    return (
      <div className="mi-cuenta__vacio">
        <h3>Aquí verás tus compras</h3>
        <p>Cada pedido queda con su fecha, lo que llevaste y en qué va.</p>
        <a className="mi-cuenta__boton mi-cuenta__boton--fuerte" href="/productos/">
          Ver productos
        </a>
      </div>
    );
  }

  return (
    <>
      <p className="mi-cuenta__cuenta" aria-live="polite">
        {lista.compras.length} de {lista.total} {lista.total === 1 ? 'compra' : 'compras'}
      </p>
      <ol className="mi-cuenta__linea">
        {lista.compras.map((compra, n) => (
          <li key={compra.id} data-estado={estadoDe(compra)}>
            {mesDe(compra.fecha) !== mesDe(lista.compras[n - 1]?.fecha) ? <h3>{mesDe(compra.fecha)}</h3> : null}
            <button
              type="button"
              className="mi-cuenta__compra"
              ref={compra.id === volviendoDe ? tarjetaDejada : undefined}
              onClick={() => {
                setVolviendoDe(null);
                setAbierta(compra.id);
              }}
            >
              <span className="mi-cuenta__renglon">
                <strong>{dia(compra.fecha)}</strong>
                <strong>{dinero(compra.total)}</strong>
              </span>
              <span>{compra.articulos}</span>
              <span className="mi-cuenta__renglon mi-cuenta__nota">
                <span>
                  {compra.estado} · {compra.canal}
                </span>
                <Adelante />
              </span>
            </button>
            <Avance compra={compra} />
          </li>
        ))}
      </ol>
      {lista.falla ? <Fallo falla={lista.falla} reintentar={lista.mas} /> : null}
      {lista.trayendo ? <Cargando /> : null}
      {lista.hayMas && !lista.trayendo && !lista.falla ? (
        <div ref={fin}>
          <button type="button" className="mi-cuenta__boton mi-cuenta__boton--ancho" onClick={lista.mas}>
            Ver más compras
          </button>
        </div>
      ) : null}
    </>
  );
}

const estadoDe = (compra: Compra): string => (compra.cancelada ? 'cancelada' : compra.avance ? 'en-camino' : 'terminada');

/** How far an order that has not arrived is: one mark for each step, and in words where it goes. */
function Avance({ compra }: { compra: Compra }): JSX.Element | null {
  if (!compra.avance) return null;
  const { pasos, va_en } = compra.avance;
  return (
    <div className="mi-cuenta__avance">
      <ol aria-label="Pasos de tu pedido">
        {pasos.map((paso, n) => (
          <li key={paso} data-hecho={n <= va_en || undefined} aria-current={n === va_en ? 'step' : undefined}>
            <span className="visually-hidden">{paso}</span>
          </li>
        ))}
      </ol>
      <p className="mi-cuenta__renglon mi-cuenta__nota" aria-hidden="true">
        <strong>{pasos[va_en]}</strong>
        <span>Sigue: {pasos[va_en + 1]}</span>
      </p>
    </div>
  );
}

function Detalle({ id, volver }: { id: string; volver: () => void }): JSX.Element {
  const compra = useCompra(id);
  const atras = useRef<HTMLButtonElement>(null);
  useEffect(() => atras.current?.focus(), []);

  return (
    <>
      <button type="button" className="mi-cuenta__boton" ref={atras} onClick={volver}>
        Volver
      </button>
      {compra.estado === 'cargando' ? <Cargando /> : null}
      {compra.estado === 'error' ? <Fallo falla={compra.falla} reintentar={compra.recargar} /> : null}
      {compra.estado === 'listo' ? (
        <div className="mi-cuenta__tarjeta">
          <h3>Compra {compra.datos.folio}</h3>
          <p className="mi-cuenta__nota">
            {dia(compra.datos.fecha)} · {compra.datos.estado} · {compra.datos.canal}
          </p>
          <Avance compra={compra.datos} />
          <ul className="mi-cuenta__filas">
            {compra.datos.renglones.map((r, n) => (
              // A line has no id of its own, and this list never changes on screen.
              <li key={`${compra.datos.id}-${n}`}>
                {r.url ? <a href={r.url}>{r.nombre}</a> : <span>{r.nombre}</span>}
                <span className="mi-cuenta__nota">{cantidad(r.cantidad, r.unidad)}</span>
                <strong>{dinero(r.importe)}</strong>
              </li>
            ))}
          </ul>
          <p className="mi-cuenta__renglon mi-cuenta__total">
            <span>Total</span>
            <strong>{dinero(compra.datos.total)}</strong>
          </p>
        </div>
      ) : null}
    </>
  );
}
