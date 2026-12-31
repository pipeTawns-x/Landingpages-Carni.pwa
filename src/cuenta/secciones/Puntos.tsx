import { Cargando, Fallo } from '../Estados';
import { cantidad, dia, dinero, mes } from '../formato';
import type { Recurso } from '../hooks';
import type { Cuenta, Resumen } from '../tipos';

interface PuntosProps {
  cuenta: Recurso<Cuenta>;
  resumen: Recurso<Resumen>;
}

export function Puntos({ cuenta, resumen }: PuntosProps): JSX.Element {
  if (cuenta.estado === 'error') return <Fallo falla={cuenta.falla} reintentar={cuenta.recargar} />;
  if (resumen.estado === 'error') return <Fallo falla={resumen.falla} reintentar={resumen.recargar} />;
  if (cuenta.estado === 'cargando' || resumen.estado === 'cargando') return <Cargando />;

  const { semana, favoritos, meses } = resumen.datos;
  const siguiente = semana.siguiente;
  const mayor = Math.max(...meses.map((m) => Number(m.total)), 1);

  return (
    <>
      <section className="mi-cuenta__semana" aria-labelledby="mi-cuenta-puntos">
        <h3 id="mi-cuenta-puntos">Tus puntos</h3>
        <p className="mi-cuenta__cifra">
          <strong>{cuenta.datos.puntos.toLocaleString('es-MX')}</strong> {cuenta.datos.puntos === 1 ? 'punto' : 'puntos'}
        </p>
        {semana.nivel && siguiente ? (
          <>
            <progress value={Number(semana.gastado)} max={Number(siguiente.desde)} aria-labelledby="mi-cuenta-falta" />
            <p className="mi-cuenta__renglon mi-cuenta__nota">
              <span>{semana.nivel}</span>
              <span>{siguiente.nombre}</span>
            </p>
            <p id="mi-cuenta-falta">
              Te faltan {dinero(siguiente.falta)} para {siguiente.nombre}
            </p>
            <p className="mi-cuenta__nota">
              Llevas {dinero(semana.gastado)}. La semana cierra el {dia(semana.termina)}.
            </p>
          </>
        ) : null}
        {semana.nivel && !siguiente ? <p>{semana.nivel}: ya estás en el nivel más alto.</p> : null}
      </section>

      <section aria-labelledby="mi-cuenta-favoritos">
        <h3 id="mi-cuenta-favoritos">Lo que más llevas</h3>
        {favoritos.length ? (
          <ul className="mi-cuenta__filas">
            {favoritos.map((f) => (
              <li key={`${f.producto ?? f.nombre}-${f.unidad}`}>
                {f.url ? <a href={f.url}>{f.nombre}</a> : <span>{f.nombre}</span>}
                <span className="mi-cuenta__nota">
                  {f.veces} {f.veces === 1 ? 'vez' : 'veces'}
                </span>
                <strong>{cantidad(f.cantidad, f.unidad)}</strong>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mi-cuenta__nota">Aquí verás tus cortes de siempre después de tu primera compra.</p>
        )}
      </section>

      {meses.length ? (
        <section aria-labelledby="mi-cuenta-meses">
          <h3 id="mi-cuenta-meses">Mes a mes</h3>
          <ul className="mi-cuenta__filas mi-cuenta__meses">
            {meses.map((m) => (
              <li key={m.mes}>
                <span>{mes(m.mes)}</span>
                <span className="mi-cuenta__nota">
                  {m.compras} {m.compras === 1 ? 'compra' : 'compras'}
                </span>
                <strong>{dinero(m.total)}</strong>
                <span className="mi-cuenta__raya" aria-hidden="true" style={{ width: `${(Number(m.total) / mayor) * 100}%` }} />
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </>
  );
}
