/** The answers of `/api/v1/cuenta/` and `/api/v1/trabajo/`, as the contract of «Mi cuenta» states them. */

export interface Cuenta {
  nombre: string;
  correo: string;
  telefono: string | null;
  puntos: number;
  nivel: string | null;
  trabaja_en_la_tienda: boolean;
}

export interface Compra {
  id: string;
  folio: string;
  fecha: string;
  canal: string;
  estado: string;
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

export interface Pedido {
  id: string;
  folio: string;
  estado: string;
  entrega: string | null;
  tipo: string;
  articulos: string[];
  telefono: string | null;
}
