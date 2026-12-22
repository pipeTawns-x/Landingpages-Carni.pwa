/** One line of the package: how much, whether it is a complement, its place, and removing it. */
import { useState } from 'react';
import { Icon, Thumb } from './icons';
import { unitLabel, type Line } from './lines';
import { fromMilli, toMilli } from './money';

interface LineRowProps {
  line: Line;
  name: string;
  price: string;
  image: string;
  first: boolean;
  last: boolean;
  onChange: (change: Partial<Line>) => void;
  onMove: (step: -1 | 1) => void;
  onRemove: () => void;
}

export function LineRow({ line, name, price, image, first, last, onChange, onMove, onRemove }: LineRowProps): JSX.Element {
  // Kilos move in quarters; what is counted moves one at a time. Neither goes down to nothing.
  const step = line.unit === 'kg' ? 250 : 1000;
  const change = (direction: -1 | 1): void => {
    const now = toMilli(line.amount) ?? 0;
    const next = now + direction * step;
    onChange({ amount: fromMilli(next > 0 ? next : now || step) });
  };
  const nameId = `package-line-${line.key}`;
  // Open when it arrives with a detail; clearing the text while typing must not close it.
  const [detailOpen] = useState(line.detail !== '');

  return (
    <li aria-labelledby={nameId} data-line={line.key} className="flex min-w-0 flex-col gap-3 rounded-control border border-border bg-surface-2 p-3">
      <div className="flex min-w-0 items-center gap-3">
        <Thumb src={image} />
        <div className="flex min-w-0 flex-1 flex-col">
          <span id={nameId} className="break-words text-ui font-semibold text-text">{name}</span>
          <span className="text-meta tabular-nums text-text-muted">{price}</span>
        </div>
        <button type="button" data-action="remove" aria-label={`Quitar ${name}`} onClick={onRemove} className="grid size-11 shrink-0 place-items-center rounded-pill text-text-muted transition-[background-color,scale] duration-160 ease-out-strong hover:bg-surface-3 hover:text-text active:scale-[0.97] motion-reduce:transition-none">
          <Icon name="close" />
        </button>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" aria-label={`Menos ${name}`} aria-disabled={(toMilli(line.amount) ?? 0) <= step} onClick={() => change(-1)} className="grid size-11 shrink-0 place-items-center rounded-control border border-border-control bg-surface-1 text-text transition-[background-color,scale] duration-160 ease-out-strong hover:bg-surface-3 active:scale-[0.97] aria-disabled:border-border aria-disabled:text-text-muted motion-reduce:transition-none">
          <Icon name="minus" />
        </button>
        <input type="text" inputMode="decimal" aria-label={`Cantidad de ${name}`} value={line.amount} onChange={(event) => onChange({ amount: event.target.value })} className="h-11 w-20 rounded-control border border-border-control bg-surface-1 text-center text-lead font-semibold tabular-nums text-text lg:text-ui" />
        <button type="button" aria-label={`Más ${name}`} onClick={() => change(1)} className="grid size-11 shrink-0 place-items-center rounded-control border border-border-control bg-surface-1 text-text transition-[background-color,scale] duration-160 ease-out-strong hover:bg-surface-3 active:scale-[0.97] motion-reduce:transition-none">
          <Icon name="plus" />
        </button>
        <span className="text-ui text-text-muted">{unitLabel(line.unit, line.amount)}</span>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <label className="inline-flex min-h-11 cursor-pointer items-center gap-2 text-ui">
          <input type="checkbox" checked={line.is_extra} onChange={(event) => onChange({ is_extra: event.target.checked })} className="size-5 accent-sand" />
          Complemento
        </label>
        <details className="min-w-0 open:order-last open:basis-full" open={detailOpen || undefined}>
          <summary className="inline-flex min-h-11 min-w-11 cursor-pointer items-center text-meta text-text-muted underline decoration-border-control underline-offset-4 hover:text-text">
            Detalle<span className="sr-only"> de {name}</span>
          </summary>
          <input type="text" aria-label={`Detalle de ${name}`} value={line.detail} maxLength={60} placeholder="Ej. 450 g" onChange={(event) => onChange({ detail: event.target.value })} className="h-11 w-full rounded-control border border-border-control bg-surface-1 px-3 text-lead text-text placeholder:text-text-muted lg:text-ui" />
        </details>
        <div className="ml-auto flex gap-2">
          <button type="button" data-action="up" aria-label={`Subir ${name}`} aria-disabled={first} onClick={() => (first ? undefined : onMove(-1))} className="grid size-11 shrink-0 place-items-center rounded-control border border-border-control bg-surface-1 text-text transition-[background-color,scale] duration-160 ease-out-strong hover:bg-surface-3 active:scale-[0.97] aria-disabled:border-border aria-disabled:text-text-muted motion-reduce:transition-none">
            <Icon name="up" />
          </button>
          <button type="button" data-action="down" aria-label={`Bajar ${name}`} aria-disabled={last} onClick={() => (last ? undefined : onMove(1))} className="grid size-11 shrink-0 place-items-center rounded-control border border-border-control bg-surface-1 text-text transition-[background-color,scale] duration-160 ease-out-strong hover:bg-surface-3 active:scale-[0.97] aria-disabled:border-border aria-disabled:text-text-muted motion-reduce:transition-none">
            <Icon name="down" />
          </button>
        </div>
      </div>
    </li>
  );
}
