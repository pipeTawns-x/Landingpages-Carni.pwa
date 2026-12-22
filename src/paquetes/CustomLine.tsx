/** The secondary way in: something the store does not count, so nothing leaves the stock. */
import { useState } from 'react';
import type { Unit } from './lines';

interface CustomLineProps {
  onAdd: (name: string, unit: Unit) => void;
}

export function CustomLine({ onAdd }: CustomLineProps): JSX.Element {
  const [name, setName] = useState('');
  const [unit, setUnit] = useState<Unit>('piece');
  const add = (): void => {
    if (!name.trim()) return;
    onAdd(name.trim(), unit);
    setName('');
  };

  return (
    <details className="min-w-0">
      <summary className="inline-flex min-h-11 cursor-pointer items-center text-ui text-text-muted underline decoration-border-control underline-offset-4 hover:text-text">
        Agregar algo que no está en el catálogo
      </summary>
      <div className="mt-2 grid gap-3 rounded-control border border-dashed border-border-control p-3 sm:grid-cols-2">
        <p className="text-meta text-text-muted sm:col-span-2">No se descuenta del inventario. Úsalo solo para lo que no cuentas, como una salsa de la casa.</p>
        <label className="flex flex-col gap-2 text-ui font-semibold">
          Qué es
          <input type="text" value={name} maxLength={80} autoComplete="off" onChange={(event) => setName(event.target.value)} onKeyDown={(event) => (event.key === 'Enter' ? add() : undefined)} className="h-12 w-full rounded-control border border-border-control bg-surface-1 px-4 text-lead font-normal text-text lg:text-ui" />
        </label>
        <label className="flex flex-col gap-2 text-ui font-semibold">
          Se cuenta en
          <select value={unit} onChange={(event) => setUnit(event.target.value as Unit)} className="h-12 w-full rounded-control border border-border-control bg-surface-1 px-4 text-lead font-normal text-text lg:text-ui">
            <option value="piece">piezas</option>
            <option value="kg">kilos</option>
            <option value="package">paquetes</option>
          </select>
        </label>
        <button type="button" onClick={add} className="inline-flex min-h-12 items-center justify-center rounded-pill border border-sand px-6 text-ui font-semibold text-text transition-[background-color,scale] duration-160 ease-out-strong hover:bg-surface-2 active:scale-[0.97] motion-reduce:transition-none sm:col-span-2">
          Agregar al paquete
        </button>
      </div>
    </details>
  );
}
