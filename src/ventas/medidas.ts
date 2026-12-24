/**
 * Las cuatro cosas que mide el tablero y cómo se lee y se escribe cada una. Es la única lista: las
 * tarjetas, las barras, el mosaico y la lista de cortes preguntan aquí.
 */
import { dineroBreve, dineroDeNumero, enteroDeNumero, kilosBreves, kilosDeNumero } from './formato';
import type { Medida, Totales } from './tipos';

export interface DatosDeMedida {
  valor: Medida;
  etiqueta: string;
  /** Para decir de qué es un porcentaje: «22.3 % de los ingresos». */
  de: string;
}

export const MEDIDAS: ReadonlyArray<DatosDeMedida> = [
  { valor: 'ingresos', etiqueta: 'Ingresos', de: 'de los ingresos' },
  { valor: 'kilos', etiqueta: 'Kilos', de: 'de los kilos' },
  { valor: 'pedidos', etiqueta: 'Pedidos', de: 'de los pedidos' },
  { valor: 'piezas', etiqueta: 'Piezas', de: 'de las piezas' }
];

/** Hasta cuántas barras caben con su nombre abajo cada una: los doce meses o las horas de un día. */
export const POCAS_BARRAS = 15;

export function datosDe(medida: Medida): DatosDeMedida {
  return MEDIDAS.find((datos) => datos.valor === medida) ?? MEDIDAS[0];
}

/** Lo que dice un total, una barra o un canal en una medida, como número: solo para medir y escribir. */
export function valorEn(totales: Totales, medida: Medida): number {
  if (medida === 'ingresos') return Number(totales.ingresos_mxn);
  if (medida === 'kilos') return Number(totales.kilos);
  return medida === 'piezas' ? totales.piezas : totales.pedidos;
}

const ESCRIBIR: Record<Medida, (valor: number) => string> = {
  ingresos: dineroDeNumero,
  kilos: kilosDeNumero,
  pedidos: enteroDeNumero,
  piezas: enteroDeNumero
};

/** La función que escribe una medida. Siempre es la misma para cada una, así una cuenta no se reinicia. */
export function formatoDe(medida: Medida): (valor: number) => string {
  return ESCRIBIR[medida];
}

/** Cómo se escribe encima de una barra, donde hay poco lugar. */
export function escribirBreve(medida: Medida, valor: number): string {
  if (medida === 'ingresos') return dineroBreve(valor);
  return medida === 'kilos' ? kilosBreves(valor) : enteroDeNumero(valor);
}
