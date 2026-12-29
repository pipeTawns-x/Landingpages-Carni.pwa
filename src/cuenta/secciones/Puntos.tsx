import { Cargando, Fallo } from '../Estados';
import { cantidad, dia, dinero, mes } from '../formato';
import { useResumen, type Recurso } from '../hooks';
import type { Cuenta } from '../tipos';

export function Puntos({ cuenta }: { cuenta: Recurso<Cuenta> }): JSX.Element {
  const resumen = useResumen();

  if (cuenta.estado === 'error') return <Fallo falla={cuenta.falla} reintentar={cuenta.recargar} />;
  if (resumen.estado === 'error') return <Fallo falla={resumen.falla} reintentar={resumen.recargar} />;
  if (cuenta.estado === 'cargando' || resumen.estado === 'cargando') return <Cargando />;

  const { semana, favoritos, meses } = resumen.datos;
  const siguiente = semana.siguiente;

  return (
    <>
      <div className="mi-cuenta__tarjeta">
        <dl className="mi-cuenta__cifras">
          <div>
            <dt>Puntos</dt>
            <dd>{cuenta.datos.puntos}</dd>
          </div>
          <div>
            <dt>Nivel de esta semana</dt>
            <dd>{semana.nivel ?? 'Sin nivel'}</dd>
          </div>
        </dl>
        {siguiente ? (
          <>
            <progress value={Number(semana.gastado)} max={Number(siguiente.desde)} aria-labelledby="mi-cuenta-falta" />
            <p id="mi-cuenta-falta">
              Te faltan {dinero(siguiente.falta)} para {siguiente.nombre}
            </p>
            <p className="mi-cuenta__nota">La semana cierra el {dia(semana.termina)}.</p>
          </>
        ) : (
          <p>Ya estás en el nivel más alto.</p>
        )}
      </div>

      <div className="mi-cuenta__tarjeta">
        <h3>Lo que más llevas</h3>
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
      </div>

      {meses.length ? (
        <div className="mi-cuenta__tarjeta">
          <h3>Mes a mes</h3>
          <ul className="mi-cuenta__filas">
            {meses.map((m) => (
              <li key={m.mes}>
                <span>{mes(m.mes)}</span>
                <span className="mi-cuenta__nota">
                  {m.compras} {m.compras === 1 ? 'compra' : 'compras'}
                </span>
                <strong>{dinero(m.total)}</strong>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </>
  );
}
