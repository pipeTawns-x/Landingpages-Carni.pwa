/**
 * The contents of a package. It keeps the hidden field `lineas` of the Django form up to date; the
 * summary and the photo note are drawn further down the same page, through portals.
 */
import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import { createPortal } from 'react-dom';
import { CustomLine } from './CustomLine';
import { Finder } from './Finder';
import { LineRow } from './LineRow';
import { Summary } from './Summary';
import { lineName, newKey, partsCents, readLines, unitLabel, writeLines, type CatalogItem, type Line, type Unit } from './lines';
import { money, toCents } from './money';

export interface BuilderProps {
  catalog: readonly CatalogItem[];
  field: HTMLInputElement;
  priceInput: HTMLInputElement | null;
  servesInput: HTMLInputElement | null;
  imageInput: HTMLInputElement | null;
  summarySlot: Element | null;
  photoSlot: Element | null;
}

/** What an input of the Django form holds, as she types. */
function useInputValue(input: HTMLInputElement | null): string {
  return useSyncExternalStore(
    (changed) => {
      input?.addEventListener('input', changed);
      input?.addEventListener('change', changed);
      return () => {
        input?.removeEventListener('input', changed);
        input?.removeEventListener('change', changed);
      };
    },
    () => input?.value ?? ''
  );
}

export function Builder({ catalog, field, priceInput, servesInput, imageInput, summarySlot, photoSlot }: BuilderProps): JSX.Element {
  const byId = useMemo(() => new Map(catalog.map((item) => [item.id, item])), [catalog]);
  const [lines, setLines] = useState<Line[]>(() => readLines(field.value, byId));
  const [news, setNews] = useState('');
  const list = useRef<HTMLDivElement>(null);
  const refocus = useRef<string | null>(null);
  const price = toCents(useInputValue(priceInput));
  const serves = Number(useInputValue(servesInput));
  const ownPhoto = useInputValue(imageInput).trim() !== '';

  useEffect(() => {
    field.value = writeLines(lines);
  }, [field, lines]);

  // A moved or removed row takes the focus with it: put it back where her finger was.
  useEffect(() => {
    if (!refocus.current) return;
    list.current?.querySelector<HTMLElement>(refocus.current)?.focus();
    refocus.current = null;
  }, [lines]);

  const add = (product: number | null, name: string, unit: Unit): void => {
    setLines((now) => [...now, { key: newKey(), product, name, amount: '1', unit, detail: '', is_extra: false }]);
    setNews(`${product === null ? name : byId.get(product)?.name} agregado`);
  };

  const move = (index: number, step: -1 | 1): void => {
    const next = [...lines];
    const [line] = next.splice(index, 1);
    next.splice(index + step, 0, line);
    refocus.current = `[data-line="${line.key}"] [data-action="${step < 0 ? 'up' : 'down'}"]`;
    setLines(next);
    setNews(`${lineName(line, byId)} pasó al lugar ${index + step + 1}`);
  };

  const remove = (index: number): void => {
    const neighbour = lines[index + 1] ?? lines[index - 1];
    if (neighbour) refocus.current = `[data-line="${neighbour.key}"] [data-action="remove"]`;
    setNews(`${lineName(lines[index], byId)} quitado`);
    setLines(lines.filter((_, place) => place !== index));
  };

  const photo = lines.map((line) => (line.product === null ? undefined : byId.get(line.product))).find((item) => item?.image);

  return (
    <div
      className="grid min-w-0 gap-5 lg:grid-cols-2 lg:items-start"
      onKeyDown={(event) => {
        // Enter in one of these boxes must not send the whole form half built.
        if (event.key === 'Enter' && event.target instanceof HTMLInputElement) event.preventDefault();
      }}
    >
      <div className="flex min-w-0 flex-col gap-4 lg:sticky lg:top-24">
        <Finder catalog={catalog} added={new Set(lines.map((line) => line.product))} onAdd={(item) => add(item.id, '', item.unit)} />
        <CustomLine onAdd={(name, unit) => add(null, name, unit)} />
      </div>
      <div ref={list} className="flex min-w-0 flex-col gap-3">
        <h3 className="font-sans text-ui font-semibold">
          En el paquete <span className="tabular-nums text-text-muted">({lines.length})</span>
        </h3>
        {lines.length === 0 ? <p className="text-ui text-text-muted">Todavía no lleva nada.</p> : null}
        <ol aria-label="En el paquete" className="flex flex-col gap-3">
          {lines.map((line, index) => {
            const item = line.product === null ? undefined : byId.get(line.product);
            return (
              <LineRow
                key={line.key}
                line={line}
                name={lineName(line, byId)}
                price={item ? `${money(toCents(item.price) ?? 0)} / ${unitLabel(item.unit, '1')}` : 'No se descuenta del inventario'}
                image={item?.image ?? ''}
                first={index === 0}
                last={index === lines.length - 1}
                onChange={(change) => setLines((now) => now.map((each) => (each.key === line.key ? { ...each, ...change } : each)))}
                onMove={(step) => move(index, step)}
                onRemove={() => remove(index)}
              />
            );
          })}
        </ol>
      </div>
      <p className="sr-only" role="status">{news}</p>
      {summarySlot
        ? createPortal(
            <Summary parts={partsCents(lines, byId)} price={price} serves={Number.isInteger(serves) && serves > 0 ? serves : null} empty={lines.length === 0} uncounted={lines.some((line) => line.product === null)} />,
            summarySlot
          )
        : null}
      {photoSlot && !ownPhoto && lines.length > 0
        ? createPortal(
            <div className="flex items-center gap-3">
              {photo ? <img className="size-24 shrink-0 rounded-control border border-border object-cover" src={photo.image} alt={`Foto de ${photo.name}`} /> : null}
              <p className="text-ui text-text-muted">
                {photo ? `Sin foto propia, se usará la de ${photo.name}.` : 'Sin foto propia se usa la de su primer corte, y lo que lleva todavía no tiene foto.'}
              </p>
            </div>,
            photoSlot
          )
        : null}
    </div>
  );
}
