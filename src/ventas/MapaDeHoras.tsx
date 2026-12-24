/**
 * A qué hora te compran: un cuadro por hora y por día de la semana, más claro mientras más pedidos
 * entraron. El momento más fuerte es el único rojo y además se dice con palabras. Cada cuadro lleva
 * su número escrito, así que en un teléfono no hay que tocar nada para leerlo.
 *
 * Es una tabla de verdad: un lector de pantalla la recorre por día y por hora.
 */
import { m } from 'motion/react';
import { useMemo } from 'react';
import { formatearHora, formatearPedidos, formatearTramo } from './formato';
import { DIAS_DE_LA_SEMANA, acomodarHoras } from './horas';
import { CURVA } from './movimiento';
import { enQuePeriodo } from './temporalidad';
import { Titulo } from './Titulo';
import type { Ventas } from './tipos';

interface MapaDeHorasProps {
  ventas: Ventas;
  id: string;
  /** Las clases que dicen dónde va en el tablero. */
  lugar: string;
}

/** Un solo color, de menos a más; lo escrito encima cambia con él para que siempre se lea. */
function tintaDelCuadro(pedidos: number, mayor: number, esElFuerte: boolean): string {
  if (pedidos === 0) return 'bg-surface-1';
  if (esElFuerte) return 'bg-red text-white';
  const parte = pedidos / mayor;
  if (parte > 0.75) return 'bg-sand text-bg';
  return parte > 0.4 ? 'bg-sand/60 text-bg' : 'bg-sand/25 text-text';
}

export function MapaDeHoras({ ventas, id, lugar }: MapaDeHorasProps): JSX.Element {
  const { columnas, paso, filas, fuerte } = useMemo(() => acomodarHoras(ventas.horas), [ventas.horas]);
  return (
    <section
      aria-labelledby={id}
      className={`flex min-w-0 flex-col gap-4 vidrio p-4 @4xl/tablero:p-6 ${lugar}`}
    >
      <header className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <Titulo id={id} corto="Horas">
          ¿A qué hora te compran?
        </Titulo>
        {fuerte ? (
          <p className="text-meta text-text-muted">
            {'Lo más fuerte: '}
            <span className="font-semibold text-text">
              {`${DIAS_DE_LA_SEMANA[fuerte.dia]} ${formatearTramo(columnas[fuerte.columna], columnas[fuerte.columna] + paso)}, ${formatearPedidos(fuerte.pedidos)}`}
            </span>
          </p>
        ) : null}
      </header>
      <table className="w-full flex-1 table-fixed border-separate border-spacing-0.5 text-meta tabular-nums @4xl/tablero:border-spacing-1">
        <caption className="sr-only">{`Pedidos por día de la semana y hora, ${enQuePeriodo(ventas)}`}</caption>
        <thead>
          <tr>
            <th scope="col" className="w-8 @4xl/tablero:w-10">
              <span className="sr-only">Día</span>
            </th>
            {columnas.map((hora, columna) => {
              const [numero, mitad] = formatearHora(hora).split(' ');
              // «am» y «pm» se ven solo donde empiezan; a un lector de pantalla se le dicen siempre.
              const conMitad = columna === 0 || (hora >= 12 && columnas[columna - 1] < 12);
              return (
                <th key={hora} scope="col" className="h-9 p-0 align-bottom font-normal text-text-muted">
                  <span className="flex flex-col items-center leading-tight">
                    {conMitad ? <span>{mitad}</span> : <span className="sr-only">{mitad}</span>}
                    <span>{numero}</span>
                  </span>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {filas.map((fila, dia) => (
            <tr key={DIAS_DE_LA_SEMANA[dia]}>
              <th scope="row" className="p-0 text-left font-normal text-text-muted">
                <span aria-hidden="true" className="capitalize">
                  {DIAS_DE_LA_SEMANA[dia].slice(0, 3)}
                </span>
                <span className="sr-only">{DIAS_DE_LA_SEMANA[dia]}</span>
              </th>
              {fila.map((pedidos, columna) => {
                const esElFuerte = fuerte !== null && fuerte.dia === dia && fuerte.columna === columna;
                return (
                  <td key={columnas[columna]} className="h-8 p-0 @4xl/tablero:h-9">
                    <m.span
                      data-hora-fuerte={esElFuerte || undefined}
                      className={`grid size-full place-items-center rounded-md font-semibold @4xl/tablero:rounded-lg ${tintaDelCuadro(pedidos, fuerte?.pedidos ?? 0, esElFuerte)}`}
                      initial={{ opacity: 0, scale: 0.8 }}
                      animate={{ opacity: 1, scale: 1 }}
                      transition={{ duration: 0.36, ease: CURVA, delay: (dia + columna) * 0.02 }}
                    >
                      {pedidos === 0 ? <span className="sr-only">0</span> : pedidos}
                    </m.span>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
