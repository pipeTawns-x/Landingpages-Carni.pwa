/** What `/api/v1/trabajo/tablero/` says: the orders of one person, by the stages that are theirs. */

export type Papel = 'carnicero' | 'repartidor';

export interface PedidoDeTrabajo {
  id: string;
  folio: string;
  /** The day of the folio when it is not today, «28 dic»: two days can share a number. */
  dia: string;
  estado: string;
  /** What to cut and pack, one text for each line of the order. */
  articulos: string[];
  nota: string;
  /** When the store promised it. */
  entrega: string;
  atrasado: boolean;
  tipo: 'pickup' | 'delivery';
  /** Whole only for who is on the way to the door; masked, or null, for everybody else. */
  telefono: string | null;
  direccion: string;
  /** The one step this person can give it next, with the text of its button. */
  mueve: { a: string; texto: string } | null;
  /** It is handed over against the six digits of the customer. */
  pide_codigo: boolean;
}

export interface Tablero {
  papel: Papel;
  nombre: string;
  /** Whether the store is open right now: out of hours the screen and the page behind rest. */
  abierta: boolean;
  columnas: { id: string; titulo: string; corto: string }[];
  pedidos: Record<string, PedidoDeTrabajo[]>;
  /** Dealt out by the store to the first one who is free, or taken by whoever is faster. */
  modo: 'automatico' | 'libre';
  /** Dealt out: how many orders wait for the next one who finishes. */
  en_fila: number;
  /** Paid orders that nobody has taken yet. */
  nuevos: PedidoDeTrabajo[];
  /** What was in their hands when the owner turned the switch: it is still theirs to finish. */
  pendientes: PedidoDeTrabajo[];
}
