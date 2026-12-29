import type { Falla } from './fallas';

export function Cargando(): JSX.Element {
  return (
    <p className="mi-cuenta__cargando" role="status">
      Cargando…
    </p>
  );
}

export function Fallo({ falla, reintentar }: { falla: Falla; reintentar: () => void }): JSX.Element {
  return (
    <div className="mi-cuenta__error" role="alert">
      <p>{falla.mensaje}</p>
      <div className="mi-cuenta__acciones">
        <button type="button" className="mi-cuenta__boton" onClick={reintentar}>
          Reintentar
        </button>
        {falla.sinCuenta ? (
          <a className="mi-cuenta__boton" href="/acceso/">
            Entrar
          </a>
        ) : null}
      </div>
    </div>
  );
}
