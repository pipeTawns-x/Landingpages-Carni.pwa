/**
 * La respuesta de `/panel/ventas/grafica/` tal como la manda el servidor.
 *
 * El dinero y los kilos viajan como TEXTO ("860.00", "4.300") para que ninguno pierda un decimal
 * en el camino, y todo total, participación y suma por día ya viene sumado por el servidor con
 * Decimal: esta isla solo los escribe. No hay aquí ningún dato de una persona.
 */

/** Lo que se puede medir en el ranking. `kilos` y `piezas` son de cortes distintos. */
export type Medida = 'kilos' | 'piezas' | 'ingresos' | 'pedidos';

export type Orden = 'mas' | 'menos';

/** Qué parte del periodo es un corte, en porcentaje con un decimal ("43.2"), por medida. */
export interface Participacion {
  kilos: string | null;
  piezas: string | null;
  ingresos: string | null;
  pedidos: string | null;
}

export interface Corte {
  /** El producto: un nombre no es único, el id sí. */
  id: number;
  nombre: string;
  /** Solo los cortes que se venden por kilo tienen kilos. */
  kilos: string | null;
  /** Solo los que se venden por pieza o por paquete tienen piezas. */
  piezas: number | null;
  ingresos_mxn: string;
  pedidos: number;
  participacion: Participacion;
}

export interface Totales {
  kilos: string;
  piezas: number;
  ingresos_mxn: string;
  /** Cada pedido una vez, aunque lleve varios cortes: no es la suma de los pedidos por corte. */
  pedidos: number;
}

/** Las ventas de un día local de la tienda. Un día sin ventas trae solo ceros. */
export interface Dia extends Totales {
  /** "2026-12-07" */
  fecha: string;
}

export interface Ventas {
  dias: number;
  desde: string;
  hasta: string;
  /** El que más ingresos dejó, primero. */
  cortes: Corte[];
  totales: Totales;
  /** Un renglón por día del periodo, del más antiguo al más reciente. */
  serie: Dia[];
}
