/**
 * En qué tiempo está el tablero. Las flechas caminan al de antes y al de después sin cambiar cuánto
 * junta cada barra, y «Hoy» regresa de un toque desde donde sea; solo aparece cuando hace falta.
 *
 * Una flecha sin a dónde ir se apaga con `aria-disabled` y no con `disabled`: así no le quita el foco a
 * quien acaba de tocarla.
 */
import { nombrarFlechas, nombrarRango } from './temporalidad';
import type { Ventas } from './tipos';

interface TiempoProps {
  ventas: Ventas;
  /** El día en que termina el tablero que se quiere ver, o null para el de hoy. */
  alIr: (hasta: string | null) => void;
}

interface PasoProps {
  nombre: string;
  /** El trazo de la flecha. */
  trazo: string;
  hasta: string | null;
  alIr: (hasta: string) => void;
}

const BOTON =
  'shrink-0 rounded-pill transition-[background-color,scale] duration-160 ease-out-strong hover:bg-surface-3 active:scale-[0.94] motion-reduce:transition-none';

function Paso({ nombre, trazo, hasta, alIr }: PasoProps): JSX.Element {
  return (
    <button
      type="button"
      aria-label={nombre}
      aria-disabled={hasta === null}
      onClick={() => {
        if (hasta !== null) alIr(hasta);
      }}
      className={`grid size-11 place-items-center ${BOTON} aria-disabled:cursor-default aria-disabled:opacity-35 aria-disabled:hover:bg-transparent aria-disabled:active:scale-100`}
    >
      <svg viewBox="0 0 20 20" className="size-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d={trazo} />
      </svg>
    </button>
  );
}

export function Tiempo({ ventas, alIr }: TiempoProps): JSX.Element {
  const flechas = nombrarFlechas(ventas);
  return (
    <>
      <div className="col-span-2 flex min-w-0 items-center justify-between @2xl/tablero:col-span-1">
        <Paso nombre={flechas.antes} trazo="m12 5-5 5 5 5" hasta={ventas.antes} alIr={alIr} />
        <p className="text-center text-ui font-medium tabular-nums">{nombrarRango(ventas)}</p>
        <Paso nombre={flechas.despues} trazo="m8 5 5 5-5 5" hasta={ventas.despues} alIr={alIr} />
      </div>
      {ventas.despues === null ? null : (
        <button
          type="button"
          onClick={() => alIr(null)}
          className={`col-start-2 row-start-1 min-h-11 border border-border-control px-4 text-ui font-semibold @2xl/tablero:col-start-auto @2xl/tablero:row-start-auto ${BOTON}`}
        >
          Hoy
        </button>
      )}
    </>
  );
}
