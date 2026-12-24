/**
 * A qué hora compran, acomodado en una tabla de siete renglones, uno por día de la semana. Aquí se
 * juntan cuentas de pedidos y nada más: son las que mandó el servidor, en la hora de la tienda.
 */
import type { HoraDeCompra } from './tipos';

/** Cuántas columnas caben con su número en un teléfono; si el día es más largo, cada una junta más horas. */
const COLUMNAS = 12;
/** Siempre se ve al menos de 9 am a 7 pm: una tarde sin pedidos también dice algo. */
const PRIMERA_HORA = 9;
const ULTIMA_HORA = 18;

export const DIAS_DE_LA_SEMANA: ReadonlyArray<string> = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo'];

export interface Horario {
  /** La hora en que empieza cada columna. */
  columnas: number[];
  /** Cuántas horas junta cada columna. */
  paso: number;
  /** Los pedidos de cada día en cada columna; el lunes va primero. */
  filas: number[][];
  /** El momento con más pedidos; en un empate, el primero de la semana. */
  fuerte: { dia: number; columna: number; pedidos: number } | null;
}

export function acomodarHoras(horas: ReadonlyArray<HoraDeCompra>): Horario {
  const primera = Math.min(PRIMERA_HORA, ...horas.map(({ hora }) => hora));
  const ultima = Math.max(ULTIMA_HORA, ...horas.map(({ hora }) => hora));
  const paso = Math.ceil((ultima - primera + 1) / COLUMNAS);
  const columnas = Array.from({ length: Math.ceil((ultima - primera + 1) / paso) }, (_, lugar) => primera + lugar * paso);
  const filas = DIAS_DE_LA_SEMANA.map(() => columnas.map(() => 0));
  for (const { dia, hora, pedidos } of horas) filas[dia][Math.floor((hora - primera) / paso)] += pedidos;

  let fuerte: Horario['fuerte'] = null;
  filas.forEach((fila, dia) =>
    fila.forEach((pedidos, columna) => {
      if (pedidos > (fuerte?.pedidos ?? 0)) fuerte = { dia, columna, pedidos };
    })
  );
  return { columnas, paso, filas, fuerte };
}
