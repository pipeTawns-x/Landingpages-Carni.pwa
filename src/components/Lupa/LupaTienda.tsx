import { useCallback, useState } from 'react';
import { FilasTerminos } from './FilasTerminos';
import { MIN_TERM_LENGTH } from './terminos';
import { useBusqueda } from './useBusqueda';
import './styles.css';

/** One suggestion, as the store's own endpoint (ventas:buscar) sends it. */
interface Sugerencia {
  nombre: string;
  url: string;
  precio: string;
  unidad: string;
  imagen: string | null;
}

export interface LupaTiendaProps {
  /** The catalogue (`/productos/`): where the form and every term send the visitor, with `?q=`. */
  accion: string;
  /** The JSON search of the store (ventas:buscar). */
  endpoint: string;
  /** Text the page already had in its fallback field, so enhancing it never loses what was typed. */
  inicial?: string;
  /** Closes the popover that holds the search. */
  alCerrar: () => void;
}

/**
 * The search of the Django pages, as Louis Vuitton does it (#544): the field drops UNDER the
 * header as a 40 rem pill, the suggestions open below it in a popin capped at
 * `min(70vh, 36rem)`, and the page stays visible, dimmed, behind. The popover that frames it
 * (backdrop, position, Escape, a tap outside) is native and lives in
 * backend/ventas/templates/ventas/parciales/_buscar.html; this fills it.
 *
 * It is an enhancement of that markup, which already works alone: a GET form to the catalogue.
 * Here the same form gets the trending terms, the recent searches (`carni_busquedas_v1`, at most
 * five) and live suggestions from the store's own endpoint. Every result and every term is a link
 * to a Django route, never to the old `products.html#/producto/{id}`.
 */
export function LupaTienda({ accion, endpoint, inicial = '', alCerrar }: LupaTiendaProps): JSX.Element {
  const [sugerencias, setSugerencias] = useState<Sugerencia[]>([]);
  const [estado, setEstado] = useState<'reposo' | 'buscando' | 'listo' | 'error'>('reposo');

  // Text, placeholder, debounce and recent searches are shared with the legacy sheet (Lupa.tsx);
  // what is its own here is only where the suggestions come from: the store's endpoint.
  const { term, query, setTerm, recientes, recordar, recordarActual, quitar, placeholder } = useBusqueda({
    inicial,
    alBuscar: async (consulta, senal) => {
      setEstado('buscando');
      try {
        const url = new URL(endpoint, window.location.href);
        url.searchParams.set('q', consulta);
        const respuesta = await fetch(url, {
          headers: { Accept: 'application/json' },
          credentials: 'same-origin',
          signal: senal
        });
        const cuerpo = (await respuesta.json()) as { resultados?: Sugerencia[]; error?: string };
        setSugerencias(cuerpo.resultados ?? []);
        setEstado(cuerpo.error ? 'error' : 'listo');
      } catch (error) {
        if ((error as Error).name !== 'AbortError') {
          setSugerencias([]);
          setEstado('error');
        }
      }
    },
    alVaciar: () => {
      setSugerencias([]);
      setEstado('reposo');
    }
  });

  const enlace = useCallback((valor: string) => `${accion}?q=${encodeURIComponent(valor)}`, [accion]);

  /* The form is a plain GET: all that is added is remembering what was searched. */
  const alEnviar = recordarActual;

  // With an empty field there is nothing to announce: the popin opens straight on the trends.
  const mensaje =
    query.length < MIN_TERM_LENGTH
      ? ''
      : estado === 'buscando'
        ? `Buscando «${query}»…`
        : estado === 'error'
          ? 'No pudimos buscar ahora. Pulsa Enter para ver el catálogo.'
          : sugerencias.length === 0
            ? `Sin resultados para «${query}». Prueba con otro corte.`
            : `${sugerencias.length} ${sugerencias.length === 1 ? 'sugerencia' : 'sugerencias'}.`;

  return (
    <div
      className="site-search__panel"
      onKeyDown={(event) => {
        if (event.key === 'Escape') {
          event.preventDefault();
          alCerrar();
        }
      }}
    >
      <h2 className="visually-hidden" id="store-search-title">
        Buscar cortes y productos
      </h2>

      <form action={accion} className="site-search__form" method="get" onSubmit={alEnviar} role="search">
        <button aria-label="Buscar" className="site-search__submit" type="submit">
          <svg aria-hidden="true" className="site-icon">
            <use href="#i-search" />
          </svg>
        </button>
        <label className="visually-hidden" htmlFor="store-search-input">
          Buscar productos
        </label>
        <input
          aria-controls="store-search-results"
          autoComplete="off"
          className="site-search__input"
          id="store-search-input"
          maxLength={80}
          name="q"
          onChange={(event) => setTerm(event.target.value)}
          placeholder={placeholder}
          spellCheck={false}
          type="search"
          value={term}
        />
        {term ? (
          <button
            aria-label="Borrar lo escrito"
            className="site-search__clear"
            onClick={() => {
              setTerm('');
              document.getElementById('store-search-input')?.focus();
            }}
            type="button"
          >
            Borrar
          </button>
        ) : null}
        <button
          aria-label="Cerrar búsqueda"
          className="site-search__close"
          data-search-close
          onClick={alCerrar}
          type="button"
        >
          <svg aria-hidden="true" className="site-icon">
            <use href="#i-close" />
          </svg>
        </button>
      </form>

      <div className="site-search__popin" data-lupa-popin>
        <p aria-live="polite" className="site-search__hint">
          {mensaje}
        </p>

        <ul className="site-search__results" id="store-search-results" role="list">
          {query.length >= MIN_TERM_LENGTH
            ? sugerencias.map((s) => (
                <li key={s.url}>
                  <a className="site-search__result" href={s.url} onClick={recordarActual}>
                    {s.imagen ? <img alt="" decoding="async" height={56} loading="lazy" src={s.imagen} width={56} /> : null}
                    <span className="site-search__name">{s.nombre}</span>
                    <span className="site-search__price">
                      ${s.precio} / {s.unidad}
                    </span>
                  </a>
                </li>
              ))
            : null}
        </ul>

        <FilasTerminos alQuitar={quitar} alUsar={recordar} enlace={enlace} recientes={recientes} />
      </div>
    </div>
  );
}
