import type { CSSProperties } from 'react';
import { formatoRetraso, partirPalabras, retrasoLetra } from './rodar';
import './styles.css';

export interface EnlaceMenu {
  texto: string;
  /** A route: the entry is a link. Without it the entry is a button that runs `alActivar`. */
  href?: string;
  actual?: boolean;
  alActivar?: () => void;
}

export interface MenuAnimadoProps {
  enlaces: EnlaceMenu[];
  etiqueta: string;
}

/**
 * The label of an entry as a text roll. The readable name is one visually hidden text; the
 * letters are decorative and hidden from screen readers, so nobody hears them one by one.
 */
export function RodarTexto({ texto }: { texto: string }): JSX.Element {
  const palabras = partirPalabras(texto);
  return (
    <>
      <span className="rodar__solo-lectores">{texto}</span>
      <span className="rodar" aria-hidden="true">
        {palabras.map((palabra, posicion) => (
          <span key={`${palabra[0].indice}`}>
            {posicion > 0 ? ' ' : null}
            <span className="rodar__palabra">
              {palabra.map(({ letra, indice, total }) => (
                <span
                  key={indice}
                  className="rodar__letra"
                  style={{ '--rodar-retraso': formatoRetraso(retrasoLetra(indice, total)) } as CSSProperties}
                >
                  <span className="rodar__capa">{letra}</span>
                  <span className="rodar__capa rodar__capa--abajo">{letra}</span>
                </span>
              ))}
            </span>
          </span>
        ))}
      </span>
    </>
  );
}

/** The section list of the menu: large uppercase entries, the roll on hover and on focus. */
export function MenuAnimado({ enlaces, etiqueta }: MenuAnimadoProps): JSX.Element {
  return (
    <nav className="menu-animado" aria-label={etiqueta}>
      {enlaces.map((enlace) =>
        enlace.href ? (
          <a key={enlace.texto} className="menu-animado__enlace" href={enlace.href} aria-current={enlace.actual ? 'page' : undefined}>
            <RodarTexto texto={enlace.texto} />
          </a>
        ) : (
          <button key={enlace.texto} className="menu-animado__enlace" type="button" onClick={enlace.alActivar}>
            <RodarTexto texto={enlace.texto} />
          </button>
        )
      )}
    </nav>
  );
}
