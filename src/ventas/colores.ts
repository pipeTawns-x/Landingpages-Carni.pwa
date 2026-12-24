/**
 * El color de cada corte y de cada canal.
 *
 * El color sigue al corte, no a su lugar: se reparte una sola vez, en el orden en que llegan del
 * servidor (el que más ingresos dejó, primero), y se queda aunque se mire otra medida o se voltee
 * la lista. Los que siguen después de los cuatro primeros comparten el gris del panel.
 *
 * Ningún color va solo: cada pieza lleva escrito su nombre y su cifra, para quien no los distingue.
 * El contraste de cada color contra la tarjeta, y el de lo escrito encima, lo comprueba
 * `backend/panel/test_inicio.py` con la hoja de estilos ya compilada.
 */
import type { Corte } from './tipos';

export interface Tinta {
  /** El relleno de una loseta o de una barra. */
  relleno: string;
  /** El color de lo escrito encima de ese relleno. */
  texto: string;
}

const TINTAS: ReadonlyArray<Tinta> = [
  { relleno: 'bg-red', texto: 'text-white' },
  { relleno: 'bg-sand', texto: 'text-bg' },
  { relleno: 'bg-chart-blue', texto: 'text-white' },
  { relleno: 'bg-chart-copper', texto: 'text-bg' }
];

export const TINTA_COMUN: Tinta = { relleno: 'bg-chart-rest', texto: 'text-white' };

export function repartirTintas(cortes: ReadonlyArray<Corte>): ReadonlyMap<number, Tinta> {
  return new Map(cortes.map((corte, indice) => [corte.id, TINTAS[indice] ?? TINTA_COMUN]));
}

const CANALES: Readonly<Record<string, string>> = {
  web: 'var(--color-red)',
  mostrador: 'var(--color-sand)',
  whatsapp: 'var(--color-chart-blue)'
};

export function colorDeCanal(canal: string): string {
  return CANALES[canal] ?? 'var(--color-chart-other)';
}
