/** The live summary: what the parts cost one by one against the price of the package. */
import { money } from './money';

interface SummaryProps {
  parts: number;
  price: number | null;
  serves: number | null;
  empty: boolean;
  uncounted: boolean;
}

export function Summary({ parts, price, serves, empty, uncounted }: SummaryProps): JSX.Element {
  if (empty) return <p className="text-meta text-text-muted">Agrega productos para ver cuánto cuestan por separado.</p>;
  const difference = price === null || parts === 0 ? 0 : price - parts;
  return (
    <div className="flex flex-col gap-3 rounded-control border border-border bg-surface-2 p-4">
      <dl className="flex flex-col gap-1 text-ui tabular-nums">
        <div className="flex items-baseline justify-between gap-3">
          <dt className="text-text-muted">Por separado</dt>
          <dd>{money(parts)}</dd>
        </div>
        {price !== null ? (
          <div className="flex items-baseline justify-between gap-3">
            <dt className="text-text-muted">El paquete</dt>
            <dd className="text-titulo font-semibold">{money(price)}</dd>
          </div>
        ) : null}
        {price !== null && serves !== null ? (
          <div className="flex items-baseline justify-between gap-3">
            <dt className="text-text-muted">Por persona</dt>
            <dd>{money(Math.round(price / serves))}</dd>
          </div>
        ) : null}
      </dl>
      {price === null ? <p className="text-meta text-text-muted">Escribe el precio para compararlo.</p> : null}
      {difference < 0 ? <p className="text-lead font-semibold">El cliente ahorra {money(-difference)}</p> : null}
      {difference > 0 ? <p className="text-lead font-semibold">Cuesta {money(difference)} más que por separado</p> : null}
      {uncounted ? <p className="text-meta text-text-muted">Lo que no está en el catálogo no entra en la cuenta.</p> : null}
    </div>
  );
}
