import { useCallback, useRef } from 'react';
import { useDispatch, useSelector } from 'react-redux';
import { SEED_PRODUCTS } from '@src/data/seedProducts';
import { buscarProductos, reiniciarResultados } from '@src/redux/slices/busquedaSlice';
import { formatearPrecio } from '@src/lib/formatearPrecio';
import type { Despacho, EstadoRaiz } from '@src/redux/store';
import type { Product } from '@src/types/database';
import { FilasTerminos } from './FilasTerminos';
import { MIN_TERM_LENGTH } from './terminos';
import { useBusqueda } from './useBusqueda';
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
  // The three states of a search (results, loading, error) live in the search slice.
  const { resultados: results, cargando: searching, error: errorBusqueda } = useSelector(
    (estado: EstadoRaiz) => estado.busqueda
  );
  const despachar = useDispatch<Despacho>();
  const inputRef = useRef<HTMLInputElement>(null);

  // Text, placeholder, debounce and recent searches are shared with the Django search.
  const { term, query, setTerm, recientes, recordar, recordarActual, quitar, placeholder } = useBusqueda({
    alBuscar: (consulta) => {
      void despachar(buscarProductos(consulta));
    },
    alVaciar: () => {
      despachar(reiniciarResultados());
    }
  });

  const { fresh, featured } = splitResults(query, results);
  const total = fresh.products.length + featured.products.length;

  const runTerm = useCallback(
    (value: string) => {
      setTerm(value);
      recordar(value);
      inputRef.current?.focus();
    },
    [setTerm, recordar]
  );

  const forgetTerm = useCallback(
    (value: string) => {
      quitar(value);
      inputRef.current?.focus();
    },
    [quitar]
  );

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
      recordarActual();
      onPickProduct(product);
    },
    [recordarActual, onPickProduct]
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
          placeholder={placeholder}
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

      <FilasTerminos alQuitar={forgetTerm} alUsar={runTerm} recientes={recientes} />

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
