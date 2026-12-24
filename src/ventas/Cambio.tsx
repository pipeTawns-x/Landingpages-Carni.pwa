import type { Comparacion } from './temporalidad';

/**
 * Cuánto cambió una medida contra lo de antes. La flecha y la palabra dicen lo mismo
 * que el color, así que el color nunca va solo.
 */
interface CambioProps {
  /** "12", "-8", "0", o null si antes no hubo nada con qué comparar. */
  cambio: string | null;
  comparacion: Comparacion;
  /** Si va encima del rojo de la tarjeta elegida, donde el verde y el rojo no se leen. */
  sobreRojo?: boolean;
}

export function Cambio({ cambio, comparacion, sobreRojo = false }: CambioProps): JSX.Element {
  const apagado = sobreRojo ? 'text-white/90' : 'text-text-muted';
  if (cambio === null) return <span className={`text-meta text-balance ${apagado}`}>{comparacion.sinVentas}</span>;

  const valor = Number(cambio);
  const [flecha, palabra] = valor > 0 ? ['↑', 'subió'] : valor < 0 ? ['↓', 'bajó'] : ['=', 'sin cambio,'];
  const color = sobreRojo ? 'border border-white/60' : valor < 0 ? 'bg-red' : 'bg-up';
  return (
    <span className={`flex flex-wrap items-center gap-x-2 gap-y-1 text-meta ${apagado}`}>
      <span className={`inline-flex items-center gap-1 rounded-md px-1.5 font-semibold text-white tabular-nums ${color}`}>
        <span aria-hidden="true">{flecha}</span>
        <span className="sr-only">{palabra}</span>
        {`${Math.abs(valor)} %`}
      </span>
      <span className="text-balance">{comparacion.contra}</span>
    </span>
  );
}
