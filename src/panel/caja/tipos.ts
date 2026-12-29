import type { ModoVenta, UnidadPeso } from '@src/lib/cotizarLinea';

/** A product as `caja_buscar` returns it: the columns the server reads to price it. */
export interface ProductoCaja {
  id: number;
  name: string;
  category: string;
  /** What it costs today. */
  price_per_kg: string;
  /** The list price, only when a discount lowers it. */
  list_price: string | null;
  price_unit: 'kg' | 'piece' | 'package';
  unit_label: string;
  sale_modes: ModoVenta[];
  asks_thickness: boolean;
  avg_piece_weight_kg: string | null;
  thickness_default_in: string | null;
}

export interface ClienteCaja {
  name: string;
  phone: string;
}

/** One line of the ticket: what the cashier asked for, never a price. */
export interface LineaTicket {
  clave: string;
  producto: ProductoCaja;
  mode: ModoVenta;
  amount: string;
  unit: UnidadPeso | null;
  thickness_in: string | null;
  note: string;
}

/** The quote of the server: `total_mxn` is what is charged, with `discount_mxn` already off. */
export interface CotizacionServidor {
  total_mxn: string;
  total_usd: string | null;
  discount_mxn: string;
  /** What to look at twice before charging (the limits of Ajustes), in words. */
  checks: string[];
  lines: Array<{ line_total_mxn: string; discount_mxn: string }>;
}

/** The quote, or why the server does not sell a line like that. */
export type RespuestaCotizacion = CotizacionServidor | { refused: string };

/** The shop, for the head of the ticket (ventas/negocio.py). */
export interface DatosTienda {
  name: string;
  lines: string[];
  phone: string;
}

export interface ConfigCaja {
  store: DatosTienda;
  currency: 'MXN' | 'USD';
  channels: Array<[string, string]>;
  payments: Array<[string, string]>;
  deliveries: Array<[string, string]>;
  /** Who the server put on the ticket (signed up in the page of the panel), or nobody. */
  customer: ClienteCaja | null;
  /** The address of the privacy notice. */
  privacy: string;
}

/** What the server did with the loyalty request of a sale (never carries the phone). */
export interface ResultadoPuntos {
  outcome: string;
  points: number;
}

/** `caja_cuenta`: a web account registered with the phone, shown masked, or none. The token is the
 * signed proof of that lookup; the server re-checks it at the charge and the cashier must confirm. */
export type BusquedaCuenta = { found: false } | { found: true; masked_name: string; token: string };

/** What the sign-up of a customer answers: the invitation to send, or what to correct. */
export type ResultadoRegistro =
  | { ok: true; name: string; invitation: string }
  | { ok: false; errors: Record<string, string>; owner: string | null };

export type ResultadoCobro =
  | {
      ok: true;
      order_url: string;
      /** The number of the day the store gave to the sale. */
      folio?: string;
      /** false when the order is saved but still to be paid (WhatsApp); the counter is paid on the spot. */
      paid?: boolean;
      points?: ResultadoPuntos;
      /** What the store charged, line by line: the ticket prints these numbers. */
      quote?: CotizacionServidor;
    }
  | { ok: false; errors: Record<string, string>; checks?: string[] };

/** The island talks to the server only through this, so a test can hand it a double. */
export interface ApiCaja {
  buscarProductos(texto: string): Promise<ProductoCaja[]>;
  buscarClientes(telefono: string): Promise<ClienteCaja[]>;
  buscarCuenta(telefono: string): Promise<BusquedaCuenta | null>;
  /** null when the server could not be reached. */
  cotizar(lineas: LineaTicket[], currency: string): Promise<RespuestaCotizacion | null>;
  cobrar(cuerpo: Record<string, unknown>): Promise<ResultadoCobro>;
  registrarCliente(datos: { nombre: string; whatsapp: string; aviso: boolean }): Promise<ResultadoRegistro>;
}
