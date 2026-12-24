/**
 * Un grupo de opciones para elegir una: botones de radio nativos dentro de una sola cápsula, donde el
 * relleno rojo se desliza a la elegida. El navegador
 * ya sabe moverse entre ellos con las flechas y decir cuál está elegida, así que no hay nada que
 * reinventar con el teclado. El foco se queda en la ficha que se tocó.
 */
import { m } from 'motion/react';
import { CURVA } from './movimiento';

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
  /** Si en una pantalla angosta se reparten todo el ancho en un renglón, para que quepan muchas. */
  repartidas?: boolean;
}

export function Opciones<T extends string | number>({ leyenda, nombre, valor, opciones, alElegir, repartidas = false }: OpcionesProps<T>): JSX.Element {
  return (
    <fieldset
      className={`vidrio-suave flex max-w-full min-w-0 p-1 ${repartidas ? 'w-full @5xl/tablero:w-fit' : 'w-fit flex-wrap'}`}
    >
      <legend className="sr-only">{leyenda}</legend>
      {opciones.map((opcion) => (
        <label key={opcion.valor} className={`relative isolate cursor-pointer ${repartidas ? 'grow' : ''}`}>
          <input
            className="peer sr-only"
            type="radio"
            name={nombre}
            value={String(opcion.valor)}
            checked={opcion.valor === valor}
            onChange={() => alElegir(opcion.valor)}
          />
          {opcion.valor === valor ? (
            <m.span
              aria-hidden="true"
              layoutId={`${nombre}-elegida`}
              transition={{ duration: 0.32, ease: CURVA }}
              className="absolute inset-0 -z-10 rounded-pill bg-red"
            />
          ) : null}
          <span
            className={`inline-flex min-h-11 items-center justify-center whitespace-nowrap rounded-pill text-text-muted transition-colors duration-160 hover:text-text peer-checked:font-semibold peer-checked:text-white peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-sand motion-reduce:transition-none ${repartidas ? 'w-full px-1 text-meta @min-[22rem]/tablero:px-2 @min-[22rem]/tablero:text-ui @5xl/tablero:px-3.5' : 'px-3.5 text-ui'}`}
          >
            {opcion.etiqueta}
          </span>
        </label>
      ))}
    </fieldset>
  );
}
