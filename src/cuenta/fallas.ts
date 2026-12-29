/** What the server says when a request fails: `{detail}`, or `{field: [text]}`. */

const SIN_CONEXION = 'No pudimos conectar. Revisa tu internet e intenta otra vez.';
const SIN_RESPUESTA = 'La tienda no pudo contestar. Intenta otra vez en un momento.';

export interface Falla {
  mensaje: string;
  /** The session ended: the way out is to sign in again. */
  sinCuenta: boolean;
  campos: Record<string, string>;
}

export function fallaDe(error: unknown): Falla {
  const { response } = (error ?? {}) as { response?: { status?: number; data?: unknown } };
  const datos = response?.data && typeof response.data === 'object' ? (response.data as Record<string, unknown>) : {};
  const campos: Record<string, string> = {};
  for (const [campo, textos] of Object.entries(datos)) {
    if (Array.isArray(textos) && campo !== 'non_field_errors') campos[campo] = textos.join(' ');
  }
  const general = Array.isArray(datos.non_field_errors) ? datos.non_field_errors.join(' ') : undefined;
  const detalle = typeof datos.detail === 'string' ? datos.detail : general;
  const sinDetalle = response ? SIN_RESPUESTA : SIN_CONEXION;
  return {
    mensaje: detalle ?? (Object.keys(campos).length ? 'Revisa los datos marcados.' : sinDetalle),
    sinCuenta: response?.status === 401,
    campos
  };
}
