import { formatearDinero } from '@src/ventas/formato';

interface Props {
  hoy: string;
  /** What it cost without the discount; null or the same amount when there is none. */
  antes: string | null;
}

/** An amount and, when a discount lowers it, the one before crossed out. */
export function Precio({ hoy, antes }: Props): JSX.Element {
  const rebajado = antes !== null && Number(antes) > Number(hoy);
  return (
    <>
      {rebajado ? (
        <>
          <s className="text-meta font-normal text-text-muted">Antes {formatearDinero(antes)}</s>{' '}
        </>
      ) : null}
      {formatearDinero(hoy)}
    </>
  );
}
