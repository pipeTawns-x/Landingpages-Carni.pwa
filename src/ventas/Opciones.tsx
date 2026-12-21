/**
 * Un grupo de opciones para elegir una: botones de radio nativos dibujados como fichas. El navegador
 * ya sabe moverse entre ellos con las flechas y decir cuál está elegida, así que no hay nada que
 * reinventar con el teclado. El foco se queda en la ficha que se tocó.
 */
interface Opcion<T> {
  valor: T;
  etiqueta: string;
}

interface OpcionesProps<T extends string | number> {
  /** Lo que lee un lector de pantalla al entrar al grupo. */
  leyenda: string;
  nombre: string;
  valor: T;
  opciones: ReadonlyArray<Opcion<T>>;
  alElegir: (valor: T) => void;
}

export function Opciones<T extends string | number>({ leyenda, nombre, valor, opciones, alElegir }: OpcionesProps<T>): JSX.Element {
  return (
    <fieldset className="flex min-w-0 flex-wrap items-center gap-2">
      <legend className="sr-only">{leyenda}</legend>
      {opciones.map((opcion) => (
        <label key={opcion.valor} className="cursor-pointer">
          <input
            className="peer sr-only"
            type="radio"
            name={nombre}
            value={String(opcion.valor)}
            checked={opcion.valor === valor}
            onChange={() => alElegir(opcion.valor)}
          />
          <span className="inline-flex min-h-11 items-center justify-center whitespace-nowrap rounded-control border border-border-control bg-surface-2 px-3 text-ui text-text transition-[background-color,scale] duration-160 ease-out-strong hover:bg-surface-3 active:scale-[0.97] peer-checked:border-red peer-checked:bg-red peer-checked:font-semibold peer-checked:text-white peer-checked:hover:bg-red-hover peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-sand motion-reduce:transition-none">
            {opcion.etiqueta}
          </span>
        </label>
      ))}
    </fieldset>
  );
}
