import { useCallback, useEffect, useRef, useState } from 'react';
import { useDispatch, useSelector } from 'react-redux';
import { SEED_PRODUCTS } from '@src/data/seedProducts';
import { buscarProductos, reiniciarResultados } from '@src/redux/slices/busquedaSlice';
import { formatearPrecio } from '@src/lib/formatearPrecio';
import type { Despacho, EstadoRaiz } from '@src/redux/store';
import type { Product } from '@src/types/database';
import './styles.css';

export interface LupaProps {
  /** What to do when the customer picks a result. The host page decides. */
  onPickProduct: (product: Product) => void;
}

/*
 * The search: the content of the shared sheet (src/ui/Hoja.tsx), which owns the overlay, the
 * close button and the focus. Here live the field, the suggestions, the result grid and the
 * three states of a search. The host (Carcasa, montarLupa, LupaConRuta) decides whether picking
 * a result closes the sheet.
 *
 * Live search goes through the search slice: restricted columns, an escaped `ilike`, at least
 * two letters, at most twelve results and a 250 ms debounce.
 */

const TENDENCIAS = ['arrachera', 'rib eye', 'pollo', 'promos'] as const;

const PALABRAS_ROTATIVAS = ['un corte', 'una promoción'] as const;

const RECIENTES_KEY = 'carni_busquedas_v1';
const MAX_RECIENTES = 5;
const DEBOUNCE_MS = 250;
const CICLO_PLACEHOLDER_MS = 4000;
const MIN_TERM_LENGTH = 2;

/* ------------------------------------------------------------------ helpers */

function categorySlug(product: Product): string {
  if (Array.isArray(product.categories)) {
    return product.categories[0]?.slug ?? '';
  }
  return product.categories?.slug ?? '';
}

function categoryName(product: Product): string {
  if (Array.isArray(product.categories) && product.categories[0]?.name) {
    return product.categories[0].name;
  }
  if (!Array.isArray(product.categories) && product.categories?.name) {
    return product.categories.name;
  }
  return 'Corte especial';
}

function priceUnit(product: Product): string {
  const slug = categorySlug(product);
  if (slug === 'merch') {
    return '/ pieza';
  }
  if (slug === 'ofertas' && !product.price_per_lb) {
    return '/ paquete';
  }
  return '/ kg';
}

function readRecientes(): string[] {
  try {
    const raw = window.localStorage.getItem(RECIENTES_KEY);
    const parsed = raw ? (JSON.parse(raw) as unknown) : [];
    return Array.isArray(parsed)
      ? parsed.filter((x): x is string => typeof x === 'string').slice(0, MAX_RECIENTES)
      : [];
  } catch {
    return [];
  }
}

function writeRecientes(terms: string[]): string[] {
  try {
    window.localStorage.setItem(RECIENTES_KEY, JSON.stringify(terms));
  } catch {
    /* No storage available: recent searches are not critical. */
  }
  return terms;
}

function rememberTerm(term: string): string[] {
  return writeRecientes([term, ...readRecientes().filter((t) => t !== term)].slice(0, MAX_RECIENTES));
}

/**
 * What the two sections of the sheet show.
 *
 * An empty live list means two different things. Before the customer searches, the sheet shows a
 * showcase (the seed's newest and promoted cuts) by NAME only: the seed's prices are not the
 * database's, so they are never shown as prices. After a real search with no match, the answer
 * is zero, and the empty state says so.
 */
interface Seccion {
  products: Product[];
  /** True for live results from the database, the only ones that show a price. */
  live: boolean;
}

function splitResults(term: string, live: Product[]): { fresh: Seccion; featured: Seccion } {
  if (live.length > 0) {
    const middle = Math.ceil(live.length / 2);
    return {
      fresh: { products: live.slice(0, middle), live: true },
      featured: { products: live.slice(middle), live: true }
    };
  }

  if (term.length >= MIN_TERM_LENGTH) {
    return { fresh: { products: [], live: true }, featured: { products: [], live: true } };
  }

  const byIdDesc = [...SEED_PRODUCTS].sort((a, b) => Number(b.id) - Number(a.id));
  return {
    fresh: { products: byIdDesc.slice(0, 6), live: false },
    featured: { products: SEED_PRODUCTS.filter((p) => p.is_promoted || p.badge).slice(0, 6), live: false }
  };
}

function Resultados({
  titulo,
  seccion,
  onPick
}: {
  titulo: string;
  seccion: Seccion;
  onPick: (product: Product) => void;
}): JSX.Element | null {
  if (seccion.products.length === 0) {
    return null;
  }
  return (
    <section>
      <h3 className="lupa__seccion-titulo">{titulo}</h3>
      <div className="lupa__rejilla">
        {seccion.products.map((product) => (
          <button className="lupa__tarjeta" key={product.id} onClick={() => onPick(product)} type="button">
            <img
              alt=""
              aria-hidden="true"
              className="lupa__foto"
              src={product.image_url ?? '/img/products/res.png'}
            />
            <span className="lupa__info">
              <strong className="lupa__nombre">{product.name}</strong>
              {seccion.live ? (
                <span className="lupa__precio">
                  {formatearPrecio(product.price_per_kg, 'vitrina')} <small>{priceUnit(product)}</small>
                </span>
              ) : (
                <span className="lupa__categoria">{categoryName(product)}</span>
              )}
            </span>
          </button>
        ))}
      </div>
    </section>
  );
}

/* ---------------------------------------------------------------- component */

export function Lupa({ onPickProduct }: LupaProps): JSX.Element {
  const [term, setTerm] = useState<string>('');
  // The three states of a search (results, loading, error) live in the search slice.
  const { resultados: results, cargando: searching, error: errorBusqueda } = useSelector(
    (estado: EstadoRaiz) => estado.busqueda
  );
  const despachar = useDispatch<Despacho>();
  const [recientes, setRecientes] = useState<string[]>(() => readRecientes());
  const [palabraIndex, setPalabraIndex] = useState<number>(0);

  const inputRef = useRef<HTMLInputElement>(null);

  /* The placeholder rotates between its words every four seconds. */
  useEffect(() => {
    const timer = window.setInterval(() => {
      setPalabraIndex((index) => (index + 1) % PALABRAS_ROTATIVAS.length);
    }, CICLO_PLACEHOLDER_MS);
    return () => window.clearInterval(timer);
  }, []);

  /* Debounced search, from two letters on: one query per pause, not one per key. */
  useEffect(() => {
    const query = term.trim();
    if (query.length < MIN_TERM_LENGTH) {
      despachar(reiniciarResultados());
      return;
    }
    const timer = window.setTimeout(() => {
      void despachar(buscarProductos(query));
    }, DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [term, despachar]);

  const query = term.trim();
  const { fresh, featured } = splitResults(query, results);
  const total = fresh.products.length + featured.products.length;

  const runTerm = useCallback((value: string) => {
    setTerm(value);
    setRecientes(rememberTerm(value.trim()));
    inputRef.current?.focus();
  }, []);

  const forgetTerm = useCallback((value: string) => {
    setRecientes(writeRecientes(readRecientes().filter((t) => t !== value)));
    inputRef.current?.focus();
  }, []);

  const handleSubmit = useCallback(
    (event: React.FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      const value = term.trim();
      if (value.length >= MIN_TERM_LENGTH) {
        runTerm(value);
      }
    },
    [term, runTerm]
  );

  /** Picking a result closes nothing: that is the host's call. */
  const handlePick = useCallback(
    (product: Product) => {
      const value = term.trim();
      if (value.length >= MIN_TERM_LENGTH) {
        setRecientes(rememberTerm(value));
      }
      onPickProduct(product);
    },
    [term, onPickProduct]
  );

  return (
    <div className="lupa">
      <form className="lupa__formulario" onSubmit={handleSubmit} role="search">
        <input
          aria-autocomplete="list"
          aria-controls="lupa-resultados"
          aria-describedby="lupa-ayuda"
          aria-label="Buscar un corte o una promoción"
          autoComplete="off"
          className="lupa__campo"
          onChange={(event) => setTerm(event.target.value)}
          placeholder={`Búsqueda de ${PALABRAS_ROTATIVAS[palabraIndex]}`}
          ref={inputRef}
          spellCheck={false}
          type="search"
          value={term}
        />
        {term ? (
          <button aria-label="Limpiar la búsqueda" className="lupa__limpiar" onClick={() => setTerm('')} type="button">
            ×
          </button>
        ) : null}
      </form>

      {/* Read once when the field takes focus; the status announces the count as it changes. */}
      <span className="lupa__solo-lectores" id="lupa-ayuda">
        Escribe al menos {MIN_TERM_LENGTH} letras. Las sugerencias aparecen debajo y se actualizan
        mientras escribes.
      </span>
      <span aria-live="polite" className="lupa__solo-lectores" role="status">
        {query.length >= MIN_TERM_LENGTH
          ? searching
            ? `Buscando ${query}`
            : `${total} resultados para ${query}`
          : ''}
      </span>

      <div aria-label="Búsquedas de tendencia" className="lupa__fila" role="group">
        <span className="lupa__etiqueta">Búsquedas de tendencias</span>
        <ul className="lupa__terminos">
          {TENDENCIAS.map((tendencia) => (
            <li key={tendencia}>
              <button className="lupa__termino" onClick={() => runTerm(tendencia)} type="button">
                {tendencia}
              </button>
            </li>
          ))}
        </ul>
      </div>

      {recientes.length > 0 ? (
        <div aria-label="Búsquedas recientes" className="lupa__fila" role="group">
          <span className="lupa__etiqueta">Recientes</span>
          <ul className="lupa__terminos">
            {recientes.map((reciente) => (
              <li className="lupa__reciente" key={reciente}>
                <button className="lupa__termino" onClick={() => runTerm(reciente)} type="button">
                  {reciente}
                </button>
                <button
                  aria-label={`Quitar «${reciente}» de recientes`}
                  className="lupa__quitar"
                  onClick={() => forgetTerm(reciente)}
                  type="button"
                >
                  <span aria-hidden="true">×</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {query.length >= MIN_TERM_LENGTH && searching && total === 0 ? (
        <p className="lupa__vacio">Buscando «{query}»…</p>
      ) : null}

      {/* A failed search is visible and can be retried; it is never covered by local data. */}
      {errorBusqueda ? (
        <p className="lupa__vacio" role="alert">
          No pudimos buscar «{query}». {errorBusqueda}{' '}
          <button type="button" onClick={() => void despachar(buscarProductos(query))}>
            Reintentar
          </button>
        </p>
      ) : null}

      <div id="lupa-resultados">
        <Resultados onPick={handlePick} seccion={fresh} titulo="Lo nuevo" />
        <Resultados onPick={handlePick} seccion={featured} titulo="Cortes destacados" />

        {query.length >= MIN_TERM_LENGTH && !searching && total === 0 ? (
          <p className="lupa__vacio">Sin resultados para «{query}». Prueba con otro corte.</p>
        ) : null}
      </div>
    </div>
  );
}
