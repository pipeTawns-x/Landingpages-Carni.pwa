/** Find a product of the catalogue by name or category and add it with one tap. */
import { useState } from 'react';
import { Icon, Thumb } from './icons';
import { unitLabel, type CatalogItem } from './lines';
import { money, toCents } from './money';

const SHOWN = 8;

/** Without accents or capitals, so "jalapeno" finds "Jalapeño". */
const plain = (text: string): string => text.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase();

interface FinderProps {
  catalog: readonly CatalogItem[];
  added: ReadonlySet<number | null>;
  onAdd: (item: CatalogItem) => void;
}

export function Finder({ catalog, added, onAdd }: FinderProps): JSX.Element {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const onSale = catalog.filter((item) => item.active);
  const categories = [...new Set(onSale.map((item) => item.category))].sort((a, b) => a.localeCompare(b, 'es'));
  const wanted = plain(query.trim());
  const looking = wanted !== '' || category !== '';
  const found = looking
    ? onSale.filter((item) => (category === '' || item.category === category) && plain(`${item.name} ${item.category}`).includes(wanted))
    : [];

  return (
    <div className="flex min-w-0 flex-col gap-3">
      <div className="flex flex-col gap-2">
        <label htmlFor="package-search" className="text-ui font-semibold">
          Buscar un producto
        </label>
        <div className="relative">
          <span className="pointer-events-none absolute top-1/2 left-4 -translate-y-1/2 text-text-muted">
            <Icon name="search" />
          </span>
          <input id="package-search" type="search" value={query} onChange={(event) => setQuery(event.target.value)} autoComplete="off" enterKeyHint="search" placeholder="Ej. arrachera" className="h-12 w-full rounded-control border border-border-control bg-surface-1 pr-4 pl-12 text-lead text-text placeholder:text-text-muted lg:text-ui" />
        </div>
      </div>
      <div role="group" aria-label="Categorías" className="-my-1 flex gap-2 overflow-x-auto py-1 sm:flex-wrap sm:overflow-visible">
        {categories.map((name) => (
          <button key={name} type="button" aria-pressed={category === name} onClick={() => setCategory(category === name ? '' : name)} className="inline-flex min-h-11 shrink-0 items-center whitespace-nowrap rounded-control border border-border-control bg-surface-2 px-3 text-ui text-text transition-[background-color,scale] duration-160 ease-out-strong hover:bg-surface-3 active:scale-[0.97] aria-pressed:border-red aria-pressed:bg-red aria-pressed:font-semibold aria-pressed:text-white motion-reduce:transition-none">
            {name}
          </button>
        ))}
      </div>
      {looking && found.length === 0 ? (
        <p className="text-ui text-text-muted">
          {wanted ? `No hay ningún producto con «${query.trim()}».` : 'No hay productos en esta categoría.'}
        </p>
      ) : null}
      {found.length > 0 ? (
        <ul role="list" aria-label="Resultados" className="flex flex-col gap-2">
          {found.slice(0, SHOWN).map((item) => {
            const there = added.has(item.id);
            const price = `${money(toCents(item.price) ?? 0)} / ${unitLabel(item.unit, '1')}`;
            return (
              <li key={item.id}>
                <button type="button" aria-disabled={there} aria-label={there ? `${item.name} ya está en el paquete` : `Agregar ${item.name}, ${price}`} onClick={() => (there ? undefined : onAdd(item))} className="group flex min-h-16 w-full items-center gap-3 rounded-control border border-border-control bg-surface-2 p-2 text-left transition-[background-color,scale] duration-160 ease-out-strong hover:bg-surface-3 active:scale-[0.99] aria-disabled:border-border aria-disabled:bg-surface-1 motion-reduce:transition-none">
                  <Thumb src={item.image} />
                  <span className="flex min-w-0 flex-1 flex-col">
                    <span className="break-words text-ui font-semibold text-text">{item.name}</span>
                    <span className="text-meta tabular-nums text-text-muted">{price}</span>
                  </span>
                  <span className="inline-flex shrink-0 items-center gap-1 pr-2 text-meta font-semibold text-sand group-aria-disabled:text-text-muted">
                    <Icon name={there ? 'check' : 'plus'} />
                    {there ? 'Ya está' : 'Agregar'}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}
      {found.length > SHOWN ? <p className="text-meta text-text-muted">Hay {found.length - SHOWN} más: escribe parte del nombre.</p> : null}
    </div>
  );
}
