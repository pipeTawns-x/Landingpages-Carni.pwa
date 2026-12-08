import { useCallback, useEffect, useState } from 'react';
import { FilasTerminos } from './FilasTerminos';
import { MIN_TERM_LENGTH } from './terminos';
import { useBusqueda } from './useBusqueda';
import './styles.css';
import { isFavorite, toggleFavorite, watchFavorites } from './favorites';

/** One suggestion, as the store's own endpoint (ventas:buscar) sends it. */
interface Sugerencia {
  nombre: string;
  url: string;
  precio: string;
  unidad: string;
  imagen: string | null;
}

export interface LupaTiendaProps {
  hasCollections?: boolean;
  /** The catalogue (`/productos/`): where the form and every term send the visitor, with `?q=`. */
  accion: string;
  /** The JSON search of the store (ventas:buscar). */
  endpoint: string;
  /** Text the page already had in its fallback field, so enhancing it never loses what was typed. */
  inicial?: string;
  /** Closes the popover that holds the search. */
  alCerrar: () => void;
}

export function LupaTienda({ accion, endpoint, inicial = '', hasCollections = false, alCerrar }: LupaTiendaProps): JSX.Element {
  const [sugerencias, setSugerencias] = useState<Sugerencia[]>([]);
  const [nuevos, setNuevos] = useState<Sugerencia[]>([]);
  const [, refresh] = useState(0);
  useEffect(() => watchFavorites(() => refresh(v => v + 1)), []);
  useEffect(() => {
    const panel = document.querySelector<HTMLElement>('[data-store-search]');
    if (!panel || hasCollections) return;
    const control = new AbortController();
    let requested = false;
    const load = async () => {
      if (requested || !panel.matches(':popover-open')) return;
      requested = true;
      try {
        const url = new URL(endpoint, location.href);
        url.searchParams.set('seccion', 'nuevo');
        const response = await fetch(url, {signal: control.signal});
        if (!response.ok) throw new Error('unavailable');
        setNuevos((await response.json()).resultados ?? []);
      } catch { requested = false; }
    };
    void load();
    panel.addEventListener('toggle', load);
    return () => { control.abort(); panel.removeEventListener('toggle', load); };
  }, [endpoint, hasCollections]);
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
        if (senal.aborted) return;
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
          : estado !== 'listo' ? '' : sugerencias.length === 0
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

      <div className="site-search__brand">CARNICERÍA<small>EL SEÑOR DE LA MISERICORDIA</small></div>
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
      <form action={accion} className="site-search__form" method="get" onSubmit={alEnviar} role="search">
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

      </form>

      <div className="site-search__popin" data-lupa-popin>
        <FilasTerminos alQuitar={quitar} alUsar={recordar} enlace={enlace} recientes={recientes} />
        {(query.length >= MIN_TERM_LENGTH || nuevos.length > 0) && <h3>{query.length >= MIN_TERM_LENGTH ? 'Resultados' : 'Lo nuevo'}</h3>}
        <p aria-live="polite" className="site-search__hint">
          {mensaje}
        </p>

        <ul className="site-search__results" id="store-search-results" role="list">
          {(query.length >= MIN_TERM_LENGTH ? sugerencias : nuevos).map((s) => (
                <li key={s.url}>
                  <a className="site-search__result" href={s.url} onClick={recordarActual}>
                    <span className="site-search__photo">{s.imagen ? <img alt="" decoding="async" height={56} loading="lazy" src={s.imagen} width={56} /> : null}</span>
                    <span className="site-search__name">{s.nombre}</span>
                    <span className="site-search__price">
                      ${s.precio} / {s.unidad}
                    </span>
                  </a>
                  <button type="button" className="store-heart" aria-label={`Favorito: ${s.nombre}`}
                    aria-pressed={isFavorite(s.url)} onClick={() => toggleFavorite(s.url)}>♥</button>
                </li>
              ))}
        </ul>
        <a className="site-search__catalogo" href={accion}>Ver todo el catálogo <span aria-hidden="true">→</span></a>

        
      </div>
    </div>
  );
}
