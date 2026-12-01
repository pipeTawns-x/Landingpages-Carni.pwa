import { TENDENCIAS } from './terminos';

export interface FilasTerminosProps {
  recientes: string[];
  /** The legacy sheet runs the term in place; the Django search sends the visitor to the catalogue. */
  alUsar: (termino: string) => void;
  alQuitar: (termino: string) => void;
  /** When given, each term is a real link to the catalogue (works before any script runs). */
  enlace?: (termino: string) => string;
}

function Termino({
  termino,
  alUsar,
  enlace
}: {
  termino: string;
  alUsar: (termino: string) => void;
  enlace?: (termino: string) => string;
}): JSX.Element {
  return enlace ? (
    <a className="lupa__termino" href={enlace(termino)} onClick={() => alUsar(termino)}>
      {termino}
    </a>
  ) : (
    <button className="lupa__termino" onClick={() => alUsar(termino)} type="button">
      {termino}
    </button>
  );
}

/**
 * «Búsquedas de tendencias» and the recent searches: the two rows under the field in the
 * Louis Vuitton search. Plain text links, centred, as in the Figma of #564, not chips.
 */
export function FilasTerminos({ recientes, alUsar, alQuitar, enlace }: FilasTerminosProps): JSX.Element {
  return (
    <>
      <div aria-label="Búsquedas de tendencia" className="lupa__fila" role="group">
        <span className="lupa__etiqueta">Búsquedas de tendencias</span>
        <ul className="lupa__terminos">
          {TENDENCIAS.map((tendencia) => (
            <li key={tendencia}>
              <Termino alUsar={alUsar} enlace={enlace} termino={tendencia} />
            </li>
          ))}
        </ul>
      </div>

      {recientes.length > 0 ? (
        <div aria-label="Búsquedas recientes" className="lupa__fila" role="group">
          <span className="lupa__etiqueta">Recientes</span>
          <ul className="lupa__terminos" data-lupa-recientes>
            {recientes.map((reciente) => (
              <li className="lupa__reciente" key={reciente}>
                <Termino alUsar={alUsar} enlace={enlace} termino={reciente} />
                <button
                  aria-label={`Quitar «${reciente}» de recientes`}
                  className="lupa__quitar"
                  onClick={() => alQuitar(reciente)}
                  type="button"
                >
                  <span aria-hidden="true">×</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </>
  );
}
