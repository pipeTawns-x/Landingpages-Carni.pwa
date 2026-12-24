/**
 * La tabla del periodo, con las mismas cifras que las tarjetas y la misma que dibuja el servidor
 * para quien no tiene script: un renglón por corte, del que más ingresos dejó, y el total al final.
 * El total de pedidos cuenta cada pedido una vez, así que no es la suma de la columna.
 */
import {
  formatearCantidad,
  formatearDinero,
  formatearVendido,
  kilosDeTabla
} from './formato';
import type { Ventas } from './tipos';

export function TablaDeVentas({ ventas }: { ventas: Ventas }): JSX.Element {
  const { cortes, totales } = ventas;

  return (
    <table className="w-full text-left text-meta tabular-nums lg:text-ui">
      <caption className="sr-only">
        Ventas por corte en el periodo, del que más ingresos dejó al que menos, con el total del periodo al final
      </caption>
      <thead>
        <tr className="text-text-muted">
          <th scope="col" className="py-2 pr-3 font-semibold">
            Corte
          </th>
          <th scope="col" className="py-2 pr-3 text-right font-semibold">
            Vendido
          </th>
          <th scope="col" className="py-2 pr-3 text-right font-semibold">
            Ingresos
          </th>
          <th scope="col" className="py-2 text-right font-semibold">
            Pedidos
          </th>
        </tr>
      </thead>
      <tbody>
        {cortes.map((corte) => (
          <tr key={corte.id} className="border-t border-border">
            <th scope="row" className="py-2 pr-3 text-left font-normal">
              {corte.nombre}
            </th>
            <td className="whitespace-nowrap py-2 pr-3 text-right">{formatearCantidad(corte, kilosDeTabla)}</td>
            <td className="py-2 pr-3 text-right">{formatearDinero(corte.ingresos_mxn)}</td>
            <td className="py-2 text-right">{corte.pedidos}</td>
          </tr>
        ))}
      </tbody>
      <tfoot>
        <tr className="border-t border-border-control font-semibold">
          <th scope="row" className="py-2 pr-3 text-left">
            Total
          </th>
          <td className="whitespace-nowrap py-2 pr-3 text-right">{formatearVendido(totales.kilos, totales.piezas, kilosDeTabla)}</td>
          <td className="py-2 pr-3 text-right">{formatearDinero(totales.ingresos_mxn)}</td>
          <td className="py-2 text-right">{totales.pedidos}</td>
        </tr>
      </tfoot>
    </table>
  );
}
