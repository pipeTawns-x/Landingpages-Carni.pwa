/** The data the page hands to the board island in its `json_script` (ventas/views/tablero.py). */

export const ESTADOS = ['confirmed', 'preparing', 'ready', 'out_for_delivery', 'delivered'] as const;
export type Estado = (typeof ESTADOS)[number];

export interface Despachador {
  /** The name saved when the collaborator took the order; empty when the session had none. */
  name: string;
  /** Two letters, or "?" when there is no name. */
  initials: string;
}

export interface Pedido {
  id: string;
  /** The number of the day (1, 2, 3…), or the code of an order from before the numbers. */
  folio: string;
  /** The day of that number when it is not today, «28 dic»: two days can share a number. */
  folioDay: string;
  customer: string;
  total: string;
  /** What to cut and pack: «1.5 kg Arrachera, 2 pz Chorizo y 1 más». */
  summary: string;
  channel: string;
  deliveryType: 'pickup' | 'delivery';
  deliveryLabel: string;
  status: Estado;
  statusLabel: string;
  secondBatch: boolean;
  late: boolean;
  /** When the store promised it, «22/12, 16:00». */
  promised: string;
  paidAgo: string;
  stageAgo: string;
  createdAt: string;
  detailUrl: string;
  moveUrl: string;
  /** Who is dispatching it; null until someone moves it to "En preparación". */
  assignee: Despachador | null;
}

export interface Movimiento {
  to: Estado;
  label: string;
}

export interface ColumnaDatos {
  status: Estado;
  label: string;
  /** The name that fits in a fifth of a phone. */
  short: string;
  orders: Pedido[];
}

export interface DatosTablero {
  csrfToken: string;
  boardUrl: string;
  columns: ColumnaDatos[];
  /** The moves the server's rules allow: by how the order leaves the store, then by status. */
  flow: Record<'pickup' | 'delivery', Partial<Record<Estado, Movimiento[]>>>;
}
