/** The answers of `/api/v1/cuenta/`, as the contract of «Mi cuenta» states them. */

export interface Cuenta {
  nombre: string;
  correo: string;
  telefono: string | null;
  puntos: number;
  nivel: string | null;
  /** 1 for the lowest level. */
  lugar_del_nivel: number | null;
  foto: string | null;
  /** The city of the address they use, never the street. */
  ubicacion: string | null;
  papel?: 'carnicero' | 'repartidor' | null;
  trabaja_en_la_tienda: boolean;
}

export interface Compra {
  id: string;
  folio: string;
  fecha: string;
  canal: string;
  estado: string;
  cancelada: boolean;
  /** The road of an order that is still on its way; null once it ended. */
  avance: { pasos: string[]; va_en: number } | null;
  articulos: string;
  total: string;
}

export interface PaginaDeCompras {
  total: number;
  siguiente: string | null;
  anterior: string | null;
  compras: Compra[];
}

export interface Renglon {
  /** null, with an empty `url`, once the store no longer sells it. */
  producto: number | null;
  nombre: string;
  cantidad: string | number;
  unidad: string;
  importe: string;
  url: string;
}

export interface CompraDetalle extends Compra {
  renglones: Renglon[];
}

export interface Resumen {
  semana: {
    gastado: string;
    nivel: string | null;
    siguiente: { nombre: string; desde: string; falta: string } | null;
    termina: string;
  };
  favoritos: {
    producto: number | null;
    nombre: string;
    veces: number;
    cantidad: string | number;
    unidad: string;
    url: string;
  }[];
  meses: { mes: string; compras: number; total: string }[];
}

export interface CamposDireccion {
  calle: string;
  ciudad: string;
  estado: string;
  pais: string;
  codigo_postal: string;
}

export interface Direccion extends CamposDireccion {
  id: number;
  en_facturas: boolean;
}

export interface Facturacion {
  direccion: number | null;
}

