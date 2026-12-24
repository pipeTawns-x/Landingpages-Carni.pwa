/**
 * La respuesta de `/panel/ventas/grafica/` tal como la manda el servidor.
 *
 * El dinero y los kilos viajan como TEXTO ("860.00", "4.300") para que ninguno pierda un decimal
 * en el camino, y todo total, participación y suma por día ya viene sumado por el servidor con
 * Decimal: esta isla solo los escribe. No hay aquí ningún dato de una persona.
 */

/** Lo que se puede medir en el tablero. `kilos` y `piezas` son de cortes distintos. */
export type Medida = 'kilos' | 'piezas' | 'ingresos' | 'pedidos';

export type Orden = 'mas' | 'menos';

/** Cuánto junta cada barra del tablero. */
export type Temporalidad = 'hora' | 'dia' | 'semana' | 'mes' | 'semestre' | 'anio';

/** Qué parte del periodo es un corte, en porcentaje con un decimal ("43.2"), por medida. */
export interface Participacion {
  kilos: string | null;
  piezas: string | null;
  ingresos: string | null;
  pedidos: string | null;
}

/** En qué se cuenta un producto. */
export type Unidad = 'kg' | 'pieza' | 'paquete';

export interface Corte {
  /** El producto: un nombre no es único, el id sí. */
  id: number;
  nombre: string;
  /** La dirección de su foto, o "" si no tiene. */
  foto: string;
  /** Su página en el panel. */
  url: string;
  unidad: Unidad;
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

/** Las ventas de una barra, en la hora de la tienda. Sin ventas trae solo ceros. */
export interface Barra extends Totales {
  /** Su primer día: "2026-12-07". */
  fecha: string;
  /** La hora que junta, cuando cada barra es una hora; si no, null. */
  hora: number | null;
}

/** De dónde llegó la venta: la tienda en línea, el mostrador o WhatsApp. */
export interface Canal extends Totales {
  canal: string;
  nombre: string;
  participacion: Participacion;
}

/** Aquello contra lo que se compara: los días de antes o, en semestres y años, el anterior. */
export interface Anterior extends Totales {
  desde: string;
  hasta: string;
}

/** Cuánto cambió cada medida contra eso, en porcentaje entero ("12", "-8"); null si antes no hubo nada. */
export type Cambio = Record<Medida, string | null>;

/** Cuántos pedidos entraron a una hora de un día de la semana (0 es lunes), en la hora de la tienda. */
export interface HoraDeCompra {
  dia: number;
  hora: number;
  pedidos: number;
}

/** Cómo salieron los pedidos: en el mostrador, para recoger o a domicilio. */
export interface Entrega {
  tipo: string;
  nombre: string;
  pedidos: number;
}

/** Los clientes del periodo, contados por su teléfono. El teléfono se queda en el servidor. */
export interface Clientes {
  nuevos: number;
  /** Los que ya habían comprado antes de que empezara el periodo. */
  regresan: number;
  /** Pedidos, no personas: sin teléfono no se sabe de quién son. */
  sin_telefono: number;
}

export interface Reembolsos {
  cuantos: number;
  importe_mxn: string;
}

export interface Ventas {
  por: Temporalidad;
  desde: string;
  hasta: string;
  /** El que más ingresos dejó, primero. */
  cortes: Corte[];
  totales: Totales;
  /** Un renglón por barra, de la más antigua a la más reciente. */
  serie: Barra[];
  /** El lugar de la barra que todavía no termina, o null si el tablero es de otro tiempo. */
  en_curso: number | null;
  /** El día con que se pide el tablero de antes, o null si antes no se vendió nada. */
  antes: string | null;
  /** El día con que se pide el que sigue, o null si este ya llega a hoy. */
  despues: string | null;
  /** Como los manda el servidor, por ingresos; la media luna los acomoda por la medida que se mira. */
  canales: Canal[];
  anterior: Anterior;
  cambio: Cambio;
  /** Los ingresos entre los pedidos, o null si no hubo ninguno. */
  compra_promedio_mxn: string | null;
  /** Solo las horas con pedidos. */
  horas: HoraDeCompra[];
  /** La forma más común, primero. */
  entregas: Entrega[];
  clientes: Clientes;
  /** Lo que sí se devolvió en el periodo. */
  reembolsos: Reembolsos;
}
